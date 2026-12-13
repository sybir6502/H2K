# H2K — przegląd protokołu (szkic 0.1)

## 1. Cele

1. Modem o wydajności porównywalnej z VARA HF/FM: praca przy SNR ok. −6 dB
   i do ~7 kbit/s w kanale 2,3 kHz na KF.
2. **Jawna, kompletna specyfikacja.** Każdy może napisać zgodną implementację.
3. Jeden stos dla KF i VHF/UHF, różniący się tylko profilem warstwy fizycznej.
4. Warstwa sieciowa odporna na rozłączenia (store-and-forward), a nie
   emulacja TCP/IP.
5. Zgodność z przepisami służby amatorskiej: brak szyfrowania treści
   i identyfikacja stacji.

## 2. Model warstwowy

```
 L5  Usługi        poczta · czat · strony MD · aplikacje · synchronizacja
 L4  Transport     komunikaty, request/response, priorytety, wznawianie
 L3  Sieć          DTN store-and-forward, routing, nazwy, cache
 L2  Łącze         sesje, ARQ/HARQ, adaptacja prędkości, UI/broadcast, ID
 L1  PHY           profile OFDM, burst, preambuła, LDPC, przeplot
 L0  Radio         audio + PTT/CAT (Hamlib) lub próbki IQ z SDR
```

Ten szkic definiuje L1 i L2. Granica L1/L2 przebiega na poziomie **bloku**:
PHY dostarcza L2 zdekodowane bloki o stałej długości wraz z flagą
poprawności (CRC) i, dla bloków niezdekodowanych, zachowuje wartości
miękkie (LLR) do łączenia przy retransmisji (HARQ).

## 3. Terminologia

| Termin | Znaczenie |
|---|---|
| **Profil** | Zestaw parametrów PHY dla typu kanału (np. `HF-W`) |
| **SL** (speed level) | Kombinacja modulacji i sprawności kodu w obrębie profilu |
| **Burst** | Jedna ciągła emisja: preambuła + nagłówek PHY + LCB + bloki danych |
| **LCB** (Link Control Block) | Blok sterujący L2 kodowany odporniej niż dane |
| **Blok** | Jedno słowo kodowe LDPC niosące K bajtów danych L2 |
| **ISS / IRS** | Stacja aktualnie wysyłająca / odbierająca dane w sesji |
| **RV** (redundancy version) | Numer wersji nadmiarowości przy retransmisji HARQ |
| **SDU** | Jednostka danych przekazana z warstwy wyższej |

## 4. Konwencje

- Kolejność bajtów: **big-endian** (sieciowa), bity numerowane od MSB = 7.
- `varint`: LEB128 bez znaku (7 bitów na bajt, MSB = kontynuacja).
- CRC-16: CRC-16/IBM-3740 (wielomian 0x1021, init 0xFFFF, bez odbicia,
  xorout 0x0000); wartość kontrolna dla „123456789” = 0x29B1.
- Pola zarezerwowane nadawca ustawia na 0, a odbiorca je ignoruje.
- Nieznane TLV odbiorca pomija (zgodność w przód).
- „MUSI”, „POWINIEN”, „MOŻE” odpowiadają MUST/SHOULD/MAY z RFC 2119.

## 5. Wymagania prawne (pasma amatorskie)

- **Brak szyfrowania** na wszystkich warstwach w trybie amatorskim.
  Dozwolone są podpisy cyfrowe (uwierzytelnienie i integralność), bo nie
  ukrywają treści.
- Kompresja jest dopuszczalna, bo algorytm jest jawny (zstd ze słownikami
  publikowanymi razem ze specyfikacją).
- **Identyfikacja:** pełny znak wywoławczy w ramkach nawiązania i zakończenia
  sesji, w ramkach bezpołączeniowych oraz okresowo w trakcie sesji
  (patrz 02-lacze.md §9). Interwał należy dostosować do lokalnych przepisów.
- Szyfrowanie MOŻE zostać zdefiniowane jako rozszerzenie wyłącznie dla
  zastosowań poza służbą amatorską; nie jest częścią tego szkicu.

## 6. Kodowanie znaku wywoławczego (`CALL`, 6 bajtów)

Znak wraz z opcjonalnym SSID (np. `SP5XYZ-1`, `SP5XYZ/P`) zapisuje się jako
ciąg do 9 znaków z alfabetu 40-elementowego, pakowany w 48 bitów
(40⁹ ≈ 2,62·10¹⁴ < 2⁴⁸).

| Wartość | Znak |
|---|---|
| 0 | dopełnienie (spacja) |
| 1–26 | `A`–`Z` |
| 27–36 | `0`–`9` |
| 37 | `-` |
| 38 | `/` |
| 39 | zarezerwowane |

Ciąg dopełnia się zerami z prawej do 9 znaków, a wartość liczy się jako
`v = ((c0·40 + c1)·40 + …)·40 + c8` i zapisuje jako 48-bitową liczbę
big-endian. Wartość 0 (same dopełnienia) oznacza **adres rozgłoszeniowy**
(„wszyscy”).

```python
ALPHABET = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/"

def call_encode(s: str) -> bytes:
    s = s.upper()
    if len(s) > 9 or any(ch not in ALPHABET[1:] for ch in s):
        raise ValueError(s)
    v = 0
    for ch in s.ljust(9):
        v = v * 40 + ALPHABET.index(ch)
    return v.to_bytes(6, "big")

def call_decode(b: bytes) -> str:
    v = int.from_bytes(b, "big")
    out = []
    for _ in range(9):
        v, r = divmod(v, 40)
        out.append(ALPHABET[r])
    return "".join(reversed(out)).rstrip()
```
