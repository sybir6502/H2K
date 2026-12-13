# H2K — interfejs modemu dla aplikacji (host API, szkic 0.1)

## 1. Założenia

- Modem działa jako **osobny proces** (usługa) obsługujący jedno radio:
  kartę dźwiękową, sterowanie PTT/CAT, warstwę L1 i L2.
- Aplikacje (demon sieciowy L3, klienci poczty, narzędzia testowe) łączą
  się z modemem przez TCP. Nie muszą znać szczegółów PHY.
- Jeden modem = jedno radio = co najwyżej **jedna sesja L2 naraz**
  (kanał half-duplex). Ramki bezpołączeniowe (UI, beacony) mogą być
  nadawane i odbierane także w trakcie sesji, w przerwach między turami.

## 2. Porty

| Port (domyślny) | Nazwa | Format | Klienci |
|---|---|---|---|
| 8515 | **sterowanie** | tekst, linie zakończone `\n` (UTF-8) | wielu |
| 8516 | **dane** | strumień bajtów sesji (tryb RAW lub RECORD) | jeden |
| 8517 | **datagramy** | ramki binarne z prefiksem długości | wielu |

- Domyślnie modem nasłuchuje **tylko na 127.0.0.1**. Nasłuch na innym adresie
  wymaga ustawienia tokenu w konfiguracji; klient MUSI wtedy wysłać
  `AUTH <token>` jako pierwsze polecenie na każdym porcie (na porcie danych
  i datagramów jako pierwszą linię tekstu zakończoną `\n`).
- Numery portów są konfigurowalne (plik konfiguracyjny lub parametry
  uruchomienia).

## 3. Port sterowania

### 3.1 Składnia

- Polecenie: `NAZWA [argument ...]`, argumenty oddzielone spacją,
  parametry nazwane jako `klucz=wartość`. Wielkość liter w nazwach
  poleceń i kluczy nie ma znaczenia.
- Na **każde** polecenie modem odpowiada dokładnie jedną linią, w kolejności
  poleceń:
  - `OK [dane]`
  - `ERR <kod> <opis>`
- **Zdarzenia asynchroniczne** zaczynają się od `!` i mogą pojawić się
  w dowolnym momencie między odpowiedziami. Otrzymuje je każdy
  podłączony klient sterujący.
- Klient MUSI ignorować nieznane zdarzenia i nieznane pary `klucz=wartość`
  (zgodność w przód).

### 3.2 Polecenia

| Polecenie | Opis |
|---|---|
| `HELLO <nazwa_klienta> <wersja_api>` | Przedstawienie się. Odpowiedź: `OK H2K modem=<wersja> api=<wersja>` |
| `AUTH <token>` | Uwierzytelnienie (gdy wymagane) |
| `MYCALL <znak> [<znak> ...]` | Własne znaki (do 4; pierwszy jest główny). Bez argumentów zwraca bieżące |
| `PROFILE <profil>` | Profil nasłuchu i domyślny dla `CONNECT`: `HF-N`, `HF-W`, `FM-N`, `FM-W` |
| `LISTEN ON\|OFF` | Przyjmowanie przychodzących sesji |
| `AUTOACCEPT ON\|OFF` | `ON` (domyślnie): sesje przyjmowane automatycznie; `OFF`: aplikacja decyduje (`ACCEPT`/`REJECT`) |
| `ACCEPT` / `REJECT [kod]` | Decyzja o oczekującej sesji przychodzącej (`!INCOMING`) |
| `CONNECT <znak> [profile=..] [sl=..]` | Nawiązanie sesji. `OK` oznacza przyjęcie polecenia, wynik przychodzi zdarzeniem |
| `DISCONNECT` | Łagodne zamknięcie: najpierw wysłanie danych z kolejki, potem `DISREQ` |
| `ABORT` | Natychmiastowe przerwanie sesji lub nawiązywania (bez `DISREQ`); kolejka zostaje skasowana |
| `DATAMODE RAW\|RECORD` | Tryb portu danych (§4); dozwolone tylko poza sesją |
| `BEACON NOW` / `BEACON <sekundy>` / `BEACON OFF` | Wysłanie beaconu lub ustawienie interwału |
| `SET <klucz>=<wartość> [...]` | Zmiana parametrów (§3.4) |
| `GET <klucz> [...]` | Odczyt parametrów: `OK klucz=wartość ...` |
| `STATUS` | `OK state=.. peer=.. profile=.. sl=.. role=.. txq=.. busy=..` |
| `AUDIO LIST` | Lista urządzeń audio: `OK in=<n>:"nazwa",... out=<n>:"nazwa",...` |
| `MONITOR ON\|OFF` | Zdarzenia `!HEARD` o wszystkich odebranych burstach (również cudzych) |
| `SPECTRUM <Hz>\|OFF` | Zdarzenia `!SPEC` z widmem do wodospadu (częstotliwość odświeżania) |
| `VERSION` | Wersja modemu i obsługiwanej specyfikacji |
| `QUIT` | Zamknięcie połączenia sterującego (modem działa dalej) |

### 3.3 Zdarzenia

| Zdarzenie | Kiedy |
|---|---|
| `!STATE <stan>` | Zmiana stanu: `IDLE`, `CONNECTING`, `CONNECTED`, `DISCONNECTING` |
| `!INCOMING <znak> profile=..` | Przychodzące `CONREQ` przy `AUTOACCEPT OFF`; brak decyzji w 3 s = `REJECT 3` |
| `!CONNECTED <znak> profile=.. session=<hex> dir=in\|out` | Sesja nawiązana |
| `!DISCONNECTED reason=<kod> [<opis>]` | Sesja zakończona lub nieudana próba (kody: 02-lacze.md §6.3) |
| `!ROLE ISS\|IRS` | Zmiana tury nadawania |
| `!LINK sl=.. snr=.. ok=.. bad=.. rate=<bit/s>` | Po każdej wymianie w sesji |
| `!TXQ <bajty>` | Zmiana liczby niepotwierdzonych bajtów w kolejce (nie częściej niż co 1 s) |
| `!PTT ON\|OFF` | Nadajnik włączony / wyłączony |
| `!BUSY ON\|OFF` | Zajętość kanału (01-phy.md §5) |
| `!HEARD <znak\|?> type=<ftype> profile=.. snr=.. [session=..]` | Odebrany burst (przy `MONITOR ON`) |
| `!BEACON <znak> profile=.. snr=.. [loc=..] [node=<hex>] [caps=<hex>]` | Odebrany beacon |
| `!SPEC <base64>` | Widmo: 8-bitowe poziomy (dB) w przedziałach po 10 Hz od 0 do 4000 Hz (`FM-W`: do 6000 Hz) |
| `!ERROR <kod> <opis>` | Błąd niezwiązany z poleceniem (np. utrata urządzenia audio, błąd PTT) |

### 3.4 Parametry (`SET` / `GET`)

| Klucz | Przykład | Opis |
|---|---|---|
| `audio_in`, `audio_out` | `2` | Numer urządzenia z `AUDIO LIST` |
| `tx_level` | `-6.0` | Poziom wyjścia audio w dBFS |
| `ptt` | `rigctld:127.0.0.1:4532`, `serial:COM3:RTS`, `cat`, `vox` | Sposób kluczowania nadajnika |
| `txdelay` | `150` | `T_txdelay` w ms |
| `sl_min`, `sl_max` | `1`, `8` | Ograniczenie poziomów prędkości |
| `bw_max` | `HF-W` | Najszerszy dopuszczalny profil (np. limity pasma) |
| `t_id` | `300` | Interwał identyfikacji w s |
| `cw_id` | `on` | Identyfikacja CW po sesji |
| `loc` | `KO02MF` | Lokator do beaconów |
| `node_id` | `<hex 8 B>` | Identyfikator węzła do beaconów (ustawia demon L3) |
| `busy_db` | `6` | Próg detektora zajętości |
| `txq_max` | `65536` | Maks. rozmiar kolejki nadawczej w bajtach (§4.3) |
| `listen_profiles` | `HF-N,HF-W` | Profile wykrywane równolegle |

Parametry zmienione przez `SET` obowiązują do restartu modemu, chyba że
dodano `persist=1`.

### 3.5 Kody błędów

| Kod | Znaczenie |
|---|---|
| 400 | Błąd składni |
| 401 | Wymagane uwierzytelnienie |
| 404 | Nieznane polecenie lub parametr |
| 409 | Niedozwolone w bieżącym stanie (np. `CONNECT` w trakcie sesji) |
| 422 | Nieprawidłowa wartość (np. zły znak wywoławczy) |
| 500 | Błąd wewnętrzny modemu |
| 503 | Brak sprzętu (audio, PTT) |

## 4. Port danych

Jeden klient naraz; kolejne połączenia są odrzucane (zamknięcie gniazda).
Dane przesyłane są tylko w stanie `CONNECTED`; bajty zapisane poza sesją
modem odrzuca, a połączenie pozostaje otwarte.

### 4.1 Tryb RAW (domyślny)

Port danych to przezroczysty strumień bajtów sesji. Modem pakuje
zapisane bajty w rekordy `proto = 0x03` (02-lacze.md §4) i przekazuje
klientowi treść odebranych rekordów `0x03`. Rekordy z innym `proto` w trybie
RAW są odrzucane, a modem zgłasza `!ERROR`. Tryb przeznaczony dla
prostych aplikacji i programów zgodnych z modelem „modem jako rura”.

### 4.2 Tryb RECORD

Klient zapisuje i odczytuje kompletne rekordy w formacie z 02-lacze.md §4:
`len (varint) | proto (1 B) | dane`. Modem nie zmienia ich zawartości.
Tryb przeznaczony dla demona sieciowego L3 (`proto = 0x02`) oraz
multipleksowania kilku protokołów w jednej sesji.

### 4.3 Sterowanie przepływem i dostarczanie

- Gdy kolejka nadawcza osiągnie `txq_max`, modem przestaje czytać z gniazda,
  a klient zostaje zablokowany przez mechanizm TCP.
- `!TXQ` raportuje bajty **niepotwierdzone przez stację zdalną**. Wartość 0
  po zapisie oznacza, że dane dotarły do partnera (na poziomie L2).
- Po `DISCONNECT` modem dosyła dane z kolejki i dopiero wtedy wysyła `DISREQ`.
  Po `ABORT` lub zerwaniu łącza niewysłane dane przepadają;
  `!DISCONNECTED` podaje wtedy `unsent=<bajty>`.
- Zamknięcie połączenia z portem danych przez klienta **nie** kończy sesji.

## 5. Port datagramów

Służy do ramek `UI` (nadawanie i odbiór) oraz do odbioru beaconów
w postaci binarnej. Każda wiadomość w obu kierunkach:

```
┌──────────┬────────┬──────────┬──────────┬───────┬───────┬─────┬────────────┐
│ len (2 B)│ typ 1B │ SRC (6 B)│ DST (6 B)│ proto │ flags │ snr │ dane       │
└──────────┴────────┴──────────┴──────────┴───────┴───────┴─────┴────────────┘
```

| Pole | Opis |
|---|---|
| `len` | Długość wiadomości bez tego pola, big-endian |
| `typ` | 0x01 = `UI` do nadania (klient → modem), 0x02 = `UI` odebrana, 0x03 = beacon odebrany, 0x04 = potwierdzenie nadania (modem → klient) |
| `SRC` | `CALL`; przy nadawaniu 0 = główny `MYCALL` |
| `DST` | `CALL`; 0 = rozgłoszenie |
| `proto` | Wartość TLV `PROTO` (02-lacze.md §3.3) |
| `flags` | Przy nadawaniu: bity 0–2 = liczba powtórzeń (0–7), bity 3–7 = SL (0 = automatycznie, wtedy SL 1). Przy odbiorze: 0 |
| `snr` | Przy odbiorze: SNR (int8, ×0,25 dB). Przy nadawaniu: 0 |
| `dane` | Treść datagramu: maks. 2048 B (`HF-*`), 8192 B (`FM-*`) |

Modem nadaje datagramy w kolejności otrzymania, po sprawdzeniu zajętości
kanału. W trakcie sesji wysyła je tylko w swojej turze, między burstami
danych. Po nadaniu odsyła wiadomość typu 0x04 z tym samym nagłówkiem
i pustymi danymi.

## 6. Przykład

```
> HELLO h2k-node 0.1
< OK H2K modem=0.1.0 api=0.1
> MYCALL SP5XYZ-1
< OK
> SET audio_in=2 audio_out=2 ptt=rigctld:127.0.0.1:4532
< OK
> PROFILE HF-W
< OK
> DATAMODE RECORD
< OK
> CONNECT SP9ABC
< OK
< !STATE CONNECTING
< !PTT ON
< !PTT OFF
< !CONNECTED SP9ABC profile=HF-W session=3fa2 dir=out
< !STATE CONNECTED
< !ROLE ISS
      (klient zapisuje rekordy na porcie 8516)
< !LINK sl=4 snr=7.25 ok=6 bad=0 rate=2210
< !TXQ 0
> DISCONNECT
< OK
< !STATE DISCONNECTING
< !DISCONNECTED reason=0
< !STATE IDLE
```

## 7. Zgodność z istniejącym oprogramowaniem

- **Adapter zgodności (opcjonalny, osobny proces):** emuluje tekstowy
  interfejs TCP używany przez popularne klienty Winlink (np. Pat), tłumacząc
  polecenia na host API H2K i używając trybu RAW. Umożliwia to korzystanie
  z H2K bez zmian w tych programach (między stacjami H2K).
- **Most KISS/AX.25 (do rozważenia):** port KISS do przenoszenia ramek AX.25
  w datagramach UI, dla APRS i istniejących aplikacji packet radio.

## 8. Otwarte decyzje

1. Czy port sterowania ma mieć również wariant JSON (jedna wiadomość = jeden
   obiekt w linii), wygodniejszy dla interfejsów WWW?
2. Jeden modem obsługujący kilka radiotelefonów (kilka kart dźwiękowych)
   czy zawsze osobny proces na każde radio? Szkic zakłada osobne procesy.
3. Czy `CONNECT` ma przyjmować listę profili w kolejności preferencji
   (np. `profile=HF-W,HF-N`)?
4. Strojenie radia (częstotliwość, tryb) przez modem czy wyłącznie przez
   demon L3 / aplikację z użyciem rigctld?
