# H2K — warstwa fizyczna L1 (szkic 0.1)

Wszystkie wartości liczbowe w tym dokumencie są **tymczasowe** i zostaną
ustalone po testach w symulatorze kanału (AWGN, Watterson: CCIR good /
moderate / poor, flutter).

## 1. Profile

| Profil | Kanał | Fs | FFT | Odstęp nośnych | Tu | CP | Ts | Nośne | Pasmo zajęte |
|---|---|---|---|---|---|---|---|---|---|
| `HF-N` | KF, SSB | 8000 Hz | 256 | 31,25 Hz | 32 ms | 4 ms | 36 ms | 16 | ~500 Hz |
| `HF-W` | KF, SSB | 8000 Hz | 256 | 31,25 Hz | 32 ms | 4 ms | 36 ms | 72 | ~2250 Hz |
| `FM-N` | FM, tor mikrofonowy | 8000 Hz | 128 | 62,5 Hz | 16 ms | 1 ms | 17 ms | 36 | ~2250 Hz |
| `FM-W` | FM, port DATA/9600 | 48000 Hz | 512 | 93,75 Hz | 10,7 ms | 0,7 ms | 11,4 ms | 56 | ~5250 Hz |

- Środek pasma: `HF-*` i `FM-N` 1500 Hz, `FM-W` 2800 Hz (zakres ok. 200–5400 Hz,
  bez składowej stałej, bo port 9600 jest zwykle sprzężony pojemnościowo).
- CP na KF (4 ms) pokrywa typowe rozmycie opóźnień do ok. 3 ms.
- `FM-W` wymaga płaskiej charakterystyki toru (bez pre-/de-emfazy);
  parametry tego profilu są najmniej pewne i zależą od testów na sprzęcie.
- Profil SDR (pasmo 25–200 kHz na 70/23 cm) zostanie zdefiniowany osobno.

## 2. Struktura burstu

```
┌──────────┬───────────┬─────────────┬────────┬────────┬─────┬────────┐
│ Preambuła│ Nagłówek  │ LCB         │ Blok 0 │ Blok 1 │ ... │ Blok n │
│ (znana)  │ PHY (32 b)│ (sterujący) │ (dane) │        │     │        │
└──────────┴───────────┴─────────────┴────────┴────────┴─────┴────────┘
  detekcja,   tryb,       kodowany       kodowane w trybie SL z nagłówka
  synchr.     długości    odpornie       (bloki przeplecione w czasie
                                          i częstotliwości)
```

Maksymalny czas trwania burstu *(tymczasowe)*: `HF-*` 5 s, `FM-*` 2,5 s.
Burst może nie zawierać bloków danych (np. samo potwierdzenie).

### 2.1 Preambuła

- `M` powtórzeń symbolu P1 z dwiema identycznymi połówkami (detekcja metodą
  Schmidla–Coxa: synchronizacja czasowa i zgrubny pomiar przesunięcia
  częstotliwości), a po nich jeden symbol odniesienia P2 (dokładna korekcja
  częstotliwości, wstępna estymacja kanału).
- `M = 4` dla `HF-*` (zysk integracji przy niskim SNR), `M = 2` dla `FM-*`.
- Sekwencje P1 i P2 są **różne dla każdego profilu**, więc odbiornik może
  równolegle wykrywać kilka profili (np. `HF-W` nasłuchuje też `HF-N`).
- Zakres akwizycji przesunięcia częstotliwości: ±60 Hz (`HF-*`),
  ±100 Hz (`FM-*`). Tolerancja dryfu zegara karty dźwiękowej: ±200 ppm.

### 2.2 Nagłówek PHY (32 bity przed kodowaniem)

| Bity | Pole | Opis |
|---|---|---|
| 5 | `sl` | Poziom prędkości bloków danych (0–31) |
| 6 | `n_blocks` | Liczba bloków danych (0–63) |
| 2 | `lcb_len` | Długość LCB: 1–4 słowa kodowe (wartość + 1) |
| 1 | `lcb_code` | Kod LCB: 0 = bardzo odporny (BPSK R1/4), 1 = odporny (BPSK R1/2) |
| 2 | zarezerwowane | 0 |
| 16 | `crc` | CRC-16 z poprzednich 16 bitów |

Nagłówek koduje się splotowo (K = 7, R = 1/2), następnie powtarza 4× na
rozłącznych nośnych (dywersyfikacja częstotliwościowa) i moduluje BPSK.
Odbiornik bez poprawnego CRC nagłówka odrzuca cały burst.

### 2.3 Blok sterujący LCB

- Słowo kodowe LCB niesie 24 bajty informacji (w tym CRC-16 L2), kodowane
  według `lcb_code` i modulowane BPSK.
- Zasada nadawcy: `lcb_code = 0` gdy `sl ≤ 2`, w przeciwnym razie `1`.
  Dzięki temu LCB (adresy, potwierdzenia) dociera także wtedy, gdy część
  bloków danych przepada.
- Zawartość LCB definiuje warstwa łącza (02-lacze.md §3).

### 2.4 Bloki danych

- Każdy blok to jedno słowo kodowe QC-LDPC niosące **K bajtów danych + CRC-16**.
- **Rodzina kodów zgodnych sprawnościowo (rate-compatible):** kod macierzysty
  R = 1/4; wyższe sprawności uzyskuje się przez punktowanie bitów parzystości.
  Retransmisja z kolejnym `RV` wysyła inny podzbiór bitów parzystości
  (HARQ z redundancją przyrostową, IR). Wybór konkretnych macierzy, np. na
  bazie kodów 5G NR BG2 lub LDPC z codec2, to otwarta decyzja (§6).
- Bity wszystkich bloków burstu przeplata się w czasie i częstotliwości
  (przeplot diagonalny), tak że zanik jednej nośnej lub krótki zanik w czasie
  rozkłada się na wiele bloków.

### 2.5 Piloty

Piloty rozproszone: co 6. nośna, przesunięcie o 2 nośne w każdym kolejnym
symbolu (gęstość 1/6). Dwie skrajne nośne są pilotami ciągłymi (śledzenie
częstotliwości i fazy). Piloty mają moc o 2,5 dB wyższą niż nośne danych.

## 3. Poziomy prędkości (SL)

Przepływność netto liczona bez narzutu preambuły i LCB, dla 5/6 nośnych
przenoszących dane. SNR mierzony w paśmie zajętym, cel dla AWGN przy
BLER ≤ 10 %; na kanale z zanikami trzeba doliczyć margines.

### `HF-W` (ok. 1667 symboli danych/s)

| SL | Modulacja | R | K [B] | bit/s | SNR cel [dB] |
|---|---|---|---|---|---|
| 1 | BPSK, powtórzenie 2× | 1/4 | 64 | ~210 | −6 |
| 2 | BPSK | 1/2 | 64 | ~830 | 0 |
| 3 | QPSK | 1/2 | 128 | ~1670 | 3 |
| 4 | QPSK | 2/3 | 128 | ~2220 | 5 |
| 5 | 8PSK | 2/3 | 256 | ~3330 | 9 |
| 6 | 16QAM | 2/3 | 256 | ~4440 | 12 |
| 7 | 16QAM | 5/6 | 256 | ~5560 | 15 |
| 8 | 32QAM | 5/6 | 256 | ~6940 | 18 |

### `HF-N` (ok. 370 symboli danych/s)

Te same SL 1–8 i sprawności co w `HF-W`; przepływności ok. 4,5× niższe
(~46 … ~1540 bit/s), K = 32 B dla SL 1–2, 64 B dla SL 3–8.

### `FM-N` i `FM-W`

SL 1–10, od BPSK R1/2 do 64QAM R5/6. Cel: `FM-N` do ~9 kbit/s, `FM-W`
do ~20 kbit/s. Tabele zostaną uzupełnione po pomiarach toru audio
popularnych radiotelefonów.

## 4. Pomiar jakości łącza

Odbiornik MUSI wyznaczać dla każdego burstu:
- SNR (z pilotów, rozdzielczość 0,25 dB),
- przesunięcie częstotliwości (Hz) i rozrzut fazy pilotów (miara zaników),
- liczbę bloków poprawnych i błędnych.

Wartości te trafiają do raportu jakości w LCB (02-lacze.md §3.3) i są
podstawą adaptacji SL po stronie nadawcy.

## 5. Wykrywanie zajętości kanału

Detektor zajętości (używany przez L2 przed nadawaniem poza sesją) zgłasza
kanał jako zajęty, gdy:
- wykryto preambułę dowolnego profilu H2K w ostatnich `T_busy` (domyślnie 3 s), lub
- energia w paśmie profilu przekracza poziom szumu o ≥ 6 dB przez ≥ 300 ms
  (inne emisje: SSB, CW, inne modemy).

## 6. Otwarte decyzje

1. Konkretne macierze QC-LDPC (5G NR BG2 kontra kody z codec2, kontra własne).
2. Czy SL 1 na KF ma używać dodatkowego rozpraszania czasowego (dłuższe
   bursty), aby schodzić poniżej −6 dB.
3. Odstęp nośnych `HF-*` (31,25 Hz) a odporność na Dopplera przy flutterze
   na trasach polarnych: może być potrzebny wariant z 62,5 Hz.
4. Kształtowanie widma (okno na krawędziach symboli) i wymagania co do
   emisji pozapasmowych.
