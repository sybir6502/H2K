# H2K — warstwa łącza L2 (szkic 0.1)

## 1. Zadania

- Sesje punkt–punkt z niezawodnym, uporządkowanym strumieniem danych
  w obie strony (half-duplex, naprzemienne role ISS/IRS).
- ARQ z selektywnym potwierdzaniem i HARQ z redundancją przyrostową.
- Adaptacja poziomu prędkości (SL) na podstawie raportów odbiorcy.
- Ramki bezpołączeniowe (UI), beacony, rozgłaszanie z kodami fontannowymi.
- Identyfikacja stacji zgodnie z przepisami.

## 2. Przegląd ramek

Typ ramki określa pole `ftype` w LCB. Jeden burst = jedna ramka L2.

| `ftype` | Nazwa | Sesja | Bloki danych | Opis |
|---|---|---|---|---|
| 0x01 | `CONREQ` | — | nie | Żądanie nawiązania sesji |
| 0x02 | `CONACK` | tak | nie | Akceptacja sesji |
| 0x03 | `CONREJ` | — | nie | Odmowa sesji |
| 0x04 | `DATA` | tak | tak | Dane (MOŻE nieść potwierdzenie) |
| 0x05 | `ACK` | tak | nie | Samo potwierdzenie i raport jakości |
| 0x06 | `DISREQ` | tak | nie | Żądanie zakończenia sesji |
| 0x07 | `DISACK` | tak | nie | Potwierdzenie zakończenia |
| 0x08 | `PING` | tak | nie | Podtrzymanie / sondowanie |
| 0x10 | `UI` | — | tak | Datagram bez potwierdzeń |
| 0x11 | `BEACON` | — | nie/tak | Ogłoszenie stacji |
| 0x12 | `FOUNTAIN` | — | tak | Rozgłaszanie obiektu kodami fontannowymi |

Pozostałe wartości są zarezerwowane; 0x30–0x3F do eksperymentów.

## 3. Format LCB

LCB ma długość `lcb_len × 24` bajtów; ostatnie 2 bajty to CRC-16 całego LCB.
Niewykorzystaną przestrzeń wypełnia się zerami (TLV typu 0x00 = koniec).

### 3.1 Część stała (6 bajtów)

| Bajty | Pole | Opis |
|---|---|---|
| 0 | `ver:2` `ftype:6` | Wersja protokołu (0) i typ ramki |
| 1 | `flags` | Patrz §3.2 |
| 2–3 | `session` | Identyfikator sesji; 0 dla ramek bezpołączeniowych |
| 4 | `burst_no` | Licznik burstów nadawcy mod 256 (wykrywanie duplikatów) |
| 5 | `last_len` | Liczba bajtów użytecznych w ostatnim bloku (0 = pełny) |

### 3.2 Flagi

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 7 | `OVER` | Nadawca oddaje kolejkę nadawania (zmiana ról ISS/IRS) |
| 6 | `MORE` | Nadawca ma kolejne dane w kolejce |
| 5 | `WANT_TX` | Nadawca (zwykle IRS) chce przejąć nadawanie |
| 4 | `POLL` | Żądanie natychmiastowego potwierdzenia |
| 3–0 | — | Zarezerwowane |

### 3.3 Pola TLV

Po części stałej następuje ciąg `typ (1 B) | długość (1 B) | wartość`.

| Typ | Nazwa | Wartość |
|---|---|---|
| 0x00 | `END` | Koniec listy (bez pola długości) |
| 0x01 | `BLOCK_MAP` | Dla każdego bloku danych 2 B: `seq:12` `rv:2` `res:2` |
| 0x02 | `ACK` | `base:12` `res:4`, a dalej bitmapa SACK (do 8 B) |
| 0x03 | `LQ` | `snr:int8` (×0,25 dB), `sl_req:5` `res:3`, `ok:8`, `bad:8` |
| 0x04 | `SRC` | `CALL` nadawcy (6 B) |
| 0x05 | `DST` | `CALL` odbiorcy (6 B; 0 = rozgłoszenie) |
| 0x06 | `CAPS` | Możliwości stacji (§3.5) |
| 0x07 | `REASON` | Kod przyczyny (1 B, §6.3) |
| 0x08 | `PROTO` | Identyfikator protokołu danych UI (1 B, §4) |
| 0x09 | `FTN` | Metadane fontanny (§10) |
| 0x0A | `LOC` | Lokator QTH (Maidenhead, 6 znaków ASCII) |
| 0x0B | `NODE_ID` | Skrót klucza publicznego węzła (8 B, pierwsze bajty SHA-256 klucza Ed25519) |
| 0x40–0x7F | — | Eksperymentalne |

Odbiorca MUSI pomijać nieznane typy TLV, korzystając z pola długości.

### 3.4 `BLOCK_MAP` i numeracja

- Bloki danych w sesji numeruje się 12-bitowym `seq` (mod 4096), osobno
  w każdym kierunku. Okno nadawcy ≤ 1024 bloki.
- `BLOCK_MAP` wymienia `seq` i `rv` każdego bloku w burście, w kolejności
  nadawania. Odbiorca zna więc numer bloku **przed** jego zdekodowaniem
  i może połączyć wartości miękkie (LLR) z wcześniej odebranymi wersjami.
- Blok nowy ma `rv = 0`; kolejne retransmisje tego samego bloku `rv = 1, 2, 3`,
  potem ponownie od 1.
- Gdy `BLOCK_MAP` nie mieści się w jednym słowie LCB, nadawca zwiększa `lcb_len`.

### 3.5 `CAPS`

| Bajty | Pole |
|---|---|
| 0 | Maska profili: bit0 `HF-N`, bit1 `HF-W`, bit2 `FM-N`, bit3 `FM-W` |
| 1 | `sl_max:5` `res:3` |
| 2 | Maks. okno odbiorcze w blokach / 16 |
| 3 | Funkcje: bit0 HARQ-IR, bit1 FOUNTAIN, bit2 kompresja L2 (zarezerw.) |

## 4. Strumień danych sesji

Bloki danych w sesji tworzą uporządkowany strumień bajtów. Warstwy wyższe
umieszczają w nim rekordy:

```
┌──────────────┬────────────┬───────────────────┐
│ len (varint) │ proto (1 B)│ dane (len bajtów) │
└──────────────┴────────────┴───────────────────┘
```

| `proto` | Znaczenie |
|---|---|
| 0x00 | Wypełnienie (ignorowane) |
| 0x01 | Zarządzanie łączem (zarezerwowane) |
| 0x02 | Warstwa sieciowa H2K (L3) |
| 0x03 | Surowy strumień aplikacji (zgodność z oprogramowaniem typu Winlink/B2F) |
| 0x80–0xFF | Eksperymentalne |

Maksymalna długość rekordu: 65535 bajtów.

## 5. Role i tura nadawania

- Po nawiązaniu sesji inicjator jest **ISS**, a odbiorca **IRS**.
- ISS wysyła bursty `DATA`; IRS po każdym burście odpowiada `ACK`
  (lub `DATA` z TLV `ACK`, jeśli ma dane i otrzymał turę).
- IRS, który ma dane, ustawia `WANT_TX`. ISS oddaje turę (flaga `OVER`),
  gdy opróżni kolejkę albo po upływie `T_hold`, co zapewnia sprawiedliwość.
- Po `OVER` role się zamieniają; pierwszy burst nowego ISS MUSI zawierać
  TLV `ACK` dla danych odebranych dotąd.
- ISS bez danych i bez `WANT_TX` od partnera wysyła co `T_keepalive` ramkę
  `PING` z `OVER`, a po `T_idle` bezczynności MOŻE zakończyć sesję.

## 6. Nawiązywanie i zamykanie sesji

### 6.1 Nawiązanie

```
 Inicjator (A)                                  Odbiorca (B)
   │  CONREQ  [SRC=A, DST=B, CAPS, session=S]       │   SL 1 profilu
   │ ─────────────────────────────────────────────► │
   │                                                │  B ocenia SNR CONREQ
   │  CONACK  [SRC=B, DST=A, CAPS, LQ(sl_req)]      │
   │ ◄───────────────────────────────────────────── │
   │  DATA / PING  (A = ISS)                        │
   │ ─────────────────────────────────────────────► │
```

- Inicjator wybiera losowy, niezerowy `session` (16 b) i przed nadaniem
  sprawdza zajętość kanału (01-phy.md §5) z losowym odczekaniem 0–2 s.
- `CONREQ` nadaje się w SL 1 żądanego profilu. Brak odpowiedzi w `T_resp`
  powoduje powtórzenie (do `N_con` razy, z losowym opóźnieniem).
- `CONACK` zawiera wybrany profil (bit w `CAPS` ustawiony tylko dla
  przyjętego profilu) i w `LQ.sl_req` sugerowany początkowy SL.
- Stacja w trybie `HF-W` MUSI przyjmować `CONREQ` w `HF-N`; sesję
  prowadzi się w węższym z profili obsługiwanych przez obie strony,
  chyba że inicjator wprost zażądał `HF-W`.

### 6.2 Zamknięcie

`DISREQ` (z `SRC` i `DST`) → `DISACK` (z `SRC` i `DST`). Brak `DISACK`
po `N_dis` próbach oznacza jednostronne zamknięcie. Sesja jest też
zamykana po `N_retry` kolejnych nieudanych wymianach (zerwanie łącza).

### 6.3 Kody przyczyny (`REASON`)

| Kod | Znaczenie |
|---|---|
| 0 | Normalne zakończenie |
| 1 | Zajęty (inna sesja) |
| 2 | Nieobsługiwany profil |
| 3 | Odmowa (polityka stacji) |
| 4 | Przekroczony czas / zerwane łącze |
| 5 | Błąd protokołu |

## 7. ARQ i HARQ

1. ISS buduje burst: najpierw bloki do retransmisji (z kolejnym `rv`),
   potem nowe bloki z okna, w limicie maksymalnego czasu burstu.
2. IRS dekoduje bloki. Dla bloków błędnych zachowuje LLR (bufor HARQ)
   i przy kolejnej wersji łączy je przed dekodowaniem.
3. IRS odpowiada TLV `ACK`:
   - `base` to pierwszy brakujący `seq` (wszystkie wcześniejsze odebrane),
   - bit *i* bitmapy SACK = 1 oznacza, że odebrano blok `base + 1 + i`.
4. Brak odpowiedzi w `T_ack` powoduje, że ISS wysyła krótki burst `DATA`
   bez bloków z flagą `POLL`. IRS odpowiada wtedy ostatnim stanem `ACK`.
5. Po `N_retry` kolejnych nieudanych wymianach łącze uznaje się za zerwane.
6. Odbiorca wykrywa duplikaty burstów po `burst_no`, a duplikaty bloków po `seq`.

Ramki `UI` nie są potwierdzane. Nadawca MOŻE je powtórzyć `n` razy.

## 8. Adaptacja prędkości

- Odbiorca w `LQ` raportuje SNR, liczbę bloków poprawnych i błędnych oraz
  sugerowany `sl_req` (najwyższy SL, którego cel SNR + margines 2 dB
  mieści się w zmierzonym SNR).
- Nadawca:
  - **podnosi** SL o 1, gdy dwa kolejne bursty przeszły bez błędów,
    a `sl_req` > bieżący SL;
  - **obniża** SL do `min(sl_req, SL − 1)`, gdy w burście było ≥ 30 % błędnych
    bloków;
  - po zadziałaniu `T_ack` obniża SL o 2 (minimum SL 1).
- Retransmisje HARQ MOGĄ być wysyłane w niższym SL niż nowe bloki tylko
  wtedy, gdy K obu poziomów jest równe; w przeciwnym razie blok jest
  dzielony na nowo dopiero w warstwie strumienia (nowe `seq`), co
  zarezerwowano na wersję 0.2.

## 9. Identyfikacja stacji

- `CONREQ`, `CONACK`, `CONREJ`, `DISREQ`, `DISACK`, `UI`, `BEACON` i
  `FOUNTAIN` MUSZĄ zawierać TLV `SRC`.
- W trakcie sesji każda strona MUSI dołączać TLV `SRC` do swojego burstu
  co najmniej co `T_id` (domyślnie 5 min, konfigurowalne).
- Implementacja POWINNA umożliwiać dodatkową identyfikację CW po zakończeniu
  sesji, jeśli wymagają tego lokalne przepisy.

## 10. Ramki bezpołączeniowe

- **`UI`**: `SRC`, `DST` (0 = rozgłoszenie), `PROTO`; dane w blokach bez
  numeracji (`BLOCK_MAP` z `seq` = indeks bloku w ramce, `rv` = 0).
  Służy do czatu rozgłoszeniowego, krótkich komunikatów i zapytań.
- **`BEACON`**: `SRC`, `CAPS`, opcjonalnie `LOC` i `NODE_ID`. Interwał
  konfigurowalny, nie częściej niż co 10 min na KF.
- **`FOUNTAIN`** (szkic): `FTN` = `obj_id` (8 B, skrót SHA-256 obiektu),
  `k` (liczba bloków źródłowych, 2 B), `obj_len` (4 B). `BLOCK_MAP` niesie
  identyfikatory symboli kodowych (ESI). Odbiorca odtwarza obiekt
  z dowolnych ~k(1+ε) poprawnych bloków (RaptorQ, RFC 6330). Szczegóły
  w wersji 0.2.

## 11. Liczniki czasu i parametry (domyślne, *tymczasowe*)

| Parametr | `HF-*` | `FM-*` | Opis |
|---|---|---|---|
| `T_txdelay` | 150 ms | 100 ms | Od PTT do początku preambuły (konfigurowalne) |
| `T_turn` | 300 ms | 200 ms | Maks. czas przełączenia odbiór/nadawanie partnera |
| `T_resp` | 8 s | 4 s | Oczekiwanie na `CONACK` |
| `T_ack` | czas burstu odp. + 2·`T_turn` + 0,5 s | j.w. | Oczekiwanie na potwierdzenie |
| `T_hold` | 20 s | 10 s | Maks. czas trzymania tury przez ISS, gdy partner chce nadawać |
| `T_keepalive` | 30 s | 15 s | `PING` przy braku danych |
| `T_idle` | 120 s | 60 s | Zamknięcie bezczynnej sesji |
| `T_id` | 5 min | 5 min | Okresowa identyfikacja |
| `N_con` | 5 | 5 | Próby `CONREQ` |
| `N_retry` | 8 | 6 | Kolejne nieudane wymiany przed zerwaniem |
| `N_dis` | 3 | 3 | Próby `DISREQ` |

## 12. Otwarte decyzje

1. Czy dopuścić bloki o różnych SL w jednym burście (np. retransmisje
   odporniej niż nowe dane)? Komplikuje nagłówek PHY.
2. Mechanizm łagodzenia konfliktów, gdy dwie stacje jednocześnie wysyłają
   `CONREQ` na zatłoczonym kanale.
3. Podpis Ed25519 w `CONREQ`/`CONACK` (uwierzytelnienie stacji): w L2
   czy dopiero w L3? Podpis to 64 B, czyli 2–3 dodatkowe słowa LCB.
4. Tryb „pełnego dupleksu” dla stacji z osobnymi kanałami nadawczym
   i odbiorczym (np. VHF/UHF w szkielecie sieci).
