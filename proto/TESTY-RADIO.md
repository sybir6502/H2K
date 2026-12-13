# Testy radiowe prototypu: FTX-1 i FT-817

Prototyp nie ma jeszcze obsługi karty dźwiękowej ani PTT, więc testy idą przez
pliki WAV: nadawanie = odtworzenie pliku przez wejście audio radia,
odbiór = nagranie wyjścia audio radia i dekodowanie nagrania.

## Sprzęt

| | Yaesu FTX-1 | Yaesu FT-817 / 817ND |
|---|---|---|
| Audio z komputera | wbudowany kodek USB („USB Audio Codec”), jeden kabel USB-C | brak karty dźwiękowej: potrzebny interfejs na gnieździe DATA (6-pin mini-DIN), np. Digirig, SignaLink lub własny |
| Poziomy DATA | — | wejście maks. 1,0 Vpp, wyjście ok. 300 mVpp |
| CAT | dwa wirtualne porty COM: „Enhanced” (CAT) i „Standard” (PTT/CAT), 38400 bd | gniazdo ACC (8-pin), kabel CAT, 4800–38400 bd |
| Hamlib | obsługiwany od wersji 4.7; numer modelu sprawdzić `rigctl -l | findstr FTX` (w źródłach pojawia się 1051) | model 1020 (FT-817) |
| Tryb | DATA-U (USB-D) | DIG z ustawieniem USER-U |
| Pasmo SSB | szersze, regulowane filtry DSP | ok. 400–2600 Hz (−6 dB) |
| Stabilność | lepsza niż FT-817 | ±4 ppm bez TCXO-9, ±0,5 ppm z TCXO-9 |

Uwaga dla FTX-1: włączenie RTS/DTR na porcie „Standard” może kluczować
nadajnik, więc programy, które otwierają ten port, mogą przypadkowo
włączyć nadawanie.

## Co to oznacza dla modemu

1. **Pasmo FT-817:** nośne HF-W zajmują 375–2594 Hz, a filtr FT-817 ma −6 dB
   przy ok. 400 i 2600 Hz. Skrajne nośne będą tłumione o kilka dB. Estymacja
   kanału i ważenie LLR to obsłużą, ale warto zmierzyć rzeczywistą charakterystykę
   (`h2k rx --chan`, niżej). Jeśli strata na brzegach będzie duża, rozważymy
   węższy profil (np. 64 nośne) albo przesunięcie środka.
2. **Odstrojenie:** ±4 ppm to do ±56 Hz na 14 MHz, ±112 Hz na 28 MHz
   i ±576 Hz na 144 MHz (SSB). Domyślnie odbiornik szuka w zakresie ±100 Hz:
   - na KF przy FT-817 bez TCXO używaj `--cfo-max 200`;
   - na 2 m / 70 cm w SSB najpierw dostrój radio ręcznie na słuch lub na
     wodospadzie, potem `--cfo-max 300`.
3. **Liniowość:** OFDM ma duży stosunek mocy szczytowej do średniej. ALC nie może
   pracować, bo zniekształcenia zabiją 16QAM. Moc ustaw niską (FT-817: 1–2 W,
   FTX-1: kilka W) i dobierz poziom audio tak, żeby wskaźnik ALC stał w miejscu.

## Przebieg testu

### 0. Bezpieczeństwo i przepisy

- Pierwsze próby na sztucznym obciążeniu albo z minimalną mocą, radia
  w tym samym pomieszczeniu (wystarczy kawałek drutu jako antena).
- Bursty nie niosą jeszcze znaku wywoławczego w nagłówku (brak warstwy łącza).
  Przy próbach na antenie identyfikuj się głosem lub CW, a znak dopisz też
  do treści (`--text "... de SP5XYZ"`).

### 1. Pomiar charakterystyki toru (bez żadnej wiedzy o radiach)

Nadawca (np. FTX-1):

```powershell
.\.venv\Scripts\h2k tx --sl 2 --text "TEST TORU de SP5XYZ" --out test_sl2.wav --level 0.5
```

Odtwórz `test_sl2.wav` na urządzeniu audio radia (np. w odtwarzaczu systemowym,
z wybranym wyjściem „USB Audio Codec”), z PTT włączonym ręcznie albo przez VOX.

Odbiorca (np. FT-817 przez interfejs) nagrywa wyjście audio radia do pliku WAV
(Audacity: mono, 8000 Hz lub 48000 Hz, 16 bit; inną częstotliwość prototyp
przeliczy sam). Potem:

```powershell
.\.venv\Scripts\h2k rx nagranie.wav --chan --cfo-max 200
```

Wynik pokaże odstrojenie, SNR i poziom na każdej grupie nośnych.

### 2. Kolejne poziomy prędkości

Powtórz z `--sl 1`, `3`, `4`, `6`, `7`, zapisując SNR i liczbę poprawnych bloków.
Plik do nadania przygotuj z dłuższym tekstem, np. `--file tekst.txt` (do 63 bloków
po 126 B).

### 3. Zamiana ról

To samo w drugą stronę: FT-817 nadaje, FTX-1 odbiera. Charakterystyki obu kierunków
mogą się różnić, bo FT-817 ma inny tor nadawczy niż FTX-1.

### Co przysłać do analizy

Nagrania `.wav` (nie są wersjonowane, `.gitignore` je pomija) i wydruki `h2k rx --chan`.
Z nagrań można odtworzyć dokładną charakterystykę toru i dostroić profil HF-W.

## Następny krok w kodzie

Bezpośrednia obsługa karty dźwiękowej i PTT (`h2k tx --device`, `h2k listen`)
przez bibliotekę `sounddevice` oraz `rigctld` lub RTS/DTR na porcie COM, żeby
nie trzeba było ręcznie odtwarzać i nagrywać plików.

## Źródła

- [Wątek Hamlib o FTX-1](https://sourceforge.net/p/hamlib/mailman/message/59196798)
- [Konfiguracja FTX-1 z WSJT-X](https://whocaresradio.com/howto/ftx1-wsjtx-cachyos)
- [Instrukcja CAT FTX-1 (kopia)](https://manuals.plus/m/dfb30b2e63a06f73fb22b4e5c5c4d7aa214ca9a45b08bb7aba4d6b795ac7cc17)
- [Instrukcja FT-817](https://rigpix.com/yaesu/ft817_manual.pdf)
- [Specyfikacja FT-817](https://qsl.net/bg7nr/radio/yaesu/FT-817/Specifications.htm)
