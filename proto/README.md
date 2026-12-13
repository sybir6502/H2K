# Prototyp modemu H2K (profil HF-W)

Prototyp warstwy fizycznej z [spec/01-phy.md](../spec/01-phy.md) w Pythonie
(numpy/scipy), służący do weryfikacji parametrów w symulatorze kanału
i do pierwszych prób na antenie przez pliki WAV.

## Uruchomienie

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .[test]
.\.venv\Scripts\python -m pytest
```

```powershell
# symulacja BLER (uwaga: wartości ujemne podawać po znaku "=")
.\.venv\Scripts\h2k sim --sl 2,3,6 --channel moderate --snr=-4:24:2 --bursts 20
# burst do pliku WAV (8 kHz, 16 bit) - można go odtworzyć przez radio
.\.venv\Scripts\h2k tx --sl 3 --text "CQ de SP5XYZ" --out burst.wav
# odbiór z nagrania
.\.venv\Scripts\h2k rx burst.wav
```

Kanały symulatora: `awgn`, `good` (0,5 ms / 0,1 Hz), `moderate` (1 ms / 0,5 Hz),
`poor` (2 ms / 1 Hz), `flutter` (0,5 ms / 10 Hz). Model Wattersona z dwiema
ścieżkami o równej mocy; SNR liczony w paśmie 2250 Hz.

## Moduły

| Plik | Zawartość |
|---|---|
| `h2k/profile.py` | Parametry HF-W, piloty, tabela SL |
| `h2k/ldpc.py` | Kod IRA-LDPC (k = 1024, R 1/2) z punktowaniem, dekoder min-sum |
| `h2k/mapping.py` | BPSK/QPSK/16QAM (Gray), demapowanie max-log |
| `h2k/modem.py` | Nadajnik i odbiornik burstu: Schmidl–Cox, P2, estymacja kanału |
| `h2k/channel.py` | AWGN, przesunięcie częstotliwości, Watterson |
| `h2k/cli.py` | `sim`, `tx`, `rx` |

## Różnice względem specyfikacji 0.1

- Nagłówek PHY: kod splotowy K=7 R1/2 (jak w spec), ale powtórzony na
  8 symbolach zamiast przeplotu w częstotliwości.
- Brak LCB: bloki danych niosą bezpośrednio dane (126 B + CRC-16).
- LDPC: osobny kod IRA dla każdej sprawności (1/4, 1/2, 2/3, 5/6) zamiast
  rodziny QC-LDPC zgodnej sprawnościowo; brak HARQ-IR.
- Brak SL 5 (8PSK) i SL 8 (32QAM); blok 128 B na wszystkich SL.
- Estymacja kanału: regresja lokalnie liniowa po pilotach z szerokością
  dobieraną walidacją krzyżową (spec nie określa metody).
- Odbiornik szuka jednego burstu w buforze (brak pracy strumieniowej).

## Wyniki wersji pierwszej (2026-12-13, przed poprawkami odporności)

Pomiary poniżej dotyczą pierwszej wersji (kod R1/2 z punktowaniem, nagłówek
z kodem powtórzeniowym, interpolacja liniowa kanału). Pomiary po poprawkach
są w toku.

8 bloków/burst, 10 burstów/punkt, CFO losowe ±30 Hz.

Próg = najniższy SNR z siatki pomiarów, przy którym BLER ≤ 10 %.
Przepływność netto uwzględnia preambułę i nagłówek.

| SL | Modulacja | AWGN | moderate | poor | Netto bit/s | Cel ze spec (AWGN) |
|---|---|---|---|---|---|---|
| 1 | BPSK R1/2 ×2 | — | ~4 dB | 4 dB | 390 | −6 dB (R1/4 ×2) |
| 2 | BPSK R1/2 | 2 dB | 8 dB | 8 dB | 763 | 0 dB |
| 3 | QPSK R1/2 | 4 dB | 12 dB* | 8 dB | 1459 | 3 dB |
| 4 | QPSK R2/3 | 6 dB | 12 dB | — | 1889 | 5 dB |
| 6 | 16QAM R2/3 | 12 dB | 24 dB* | 20 dB | 3417 | 12 dB |
| 7 | 16QAM R3/4 | 14 dB | — | — | 3761 | 15 dB (R5/6) |

\* Siatka co 4 dB i tylko 80 bloków na punkt: wyniki dla kanałów z zanikami
są orientacyjne. Na `moderate` SL 3 ma BLER 7,5 % już przy 8 dB.

Wnioski:
- Na AWGN prototyp jest w granicach ok. 1–2 dB od celów ze specyfikacji.
  Estymator SNR myli się o mniej niż 1 dB.
- Na kanałach z zanikami potrzebny jest margines 4–10 dB. Największe zyski
  powinny dać: kod macierzysty R 1/4 z HARQ-IR, przeplot dłuższy niż jeden
  burst i wygładzanie estymaty kanału (obecnie liniowa interpolacja surowych
  pilotów).
- Najsłabsze ogniwo przy niskim SNR to nagłówek (kod powtórzeniowy):
  przy −4 dB dekoduje się w 10–70 % przypadków.
