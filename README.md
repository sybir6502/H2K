# H2K — otwarty stos sieciowy dla łączności radiowej

Roboczy projekt modemu i stosu sieciowego dla pasm amatorskich (KF, VHF/UHF):
otwarty, jawnie wyspecyfikowany odpowiednik modemów klasy VARA, rozszerzony
o warstwę sieciową typu store-and-forward i usługi (poczta, czat, strony
Markdown, synchronizacja danych).

## Specyfikacja

| Dokument | Zakres | Stan |
|---|---|---|
| [spec/00-przeglad.md](spec/00-przeglad.md) | Cele, warstwy, konwencje, wymagania prawne | szkic 0.1 |
| [spec/01-phy.md](spec/01-phy.md) | Warstwa fizyczna: profile, burst, preambuła, kodowanie | szkic 0.1 |
| [spec/02-lacze.md](spec/02-lacze.md) | Warstwa łącza: ramki, sesje, ARQ/HARQ, adaptacja | szkic 0.1 |
| [spec/03-host-api.md](spec/03-host-api.md) | Interfejs modemu dla aplikacji (porty TCP: sterowanie, dane, datagramy) | szkic 0.1 |
| [spec/04-siec.md](spec/04-siec.md) | Warstwa sieciowa: bundle DTN, tożsamość, kontakty, routing, rozgłaszanie | szkic 0.1 |
| [spec/05-uslugi.md](spec/05-uslugi.md) | Usługi: obiekty, katalog, poczta, czat, strony MD i aplikacje, synchronizacja, pozycja, alarmy | szkic 0.1 |

Wartości liczbowe oznaczone jako *(tymczasowe)* wymagają weryfikacji
w symulatorze kanału przed zamrożeniem specyfikacji.

## Prototyp

[proto/](proto/README.md) — prototyp modemu HF-W w Pythonie: OFDM, LDPC,
symulator kanału KF (AWGN, Watterson), nadawanie i odbiór przez pliki WAV,
wyniki pierwszych pomiarów BLER.
