# H2K — warstwa sieciowa L3 (szkic 0.1)

## 1. Założenia

- **Model DTN (delay-tolerant networking), store-and-forward.** Węzeł przyjmuje
  pakiet (*bundle*), przechowuje go i przekazuje dalej, gdy pojawi się okazja:
  sesja z sąsiadem, zaplanowane okno na KF, łącze internetowe albo nośnik USB.
  Nie zakłada się istnienia ścieżki od nadawcy do odbiorcy w danej chwili.
- **Bundle jest samodzielny:** niesie adres nadawcy, odbiorcy, czas życia
  i opcjonalnie podpis. Każdy węzeł może go zweryfikować bez kontaktu
  z nadawcą.
- **Brak szyfrowania**, podpisy Ed25519 (00-przeglad.md §5).
- **Oszczędność czasu antenowego ma pierwszeństwo przed elegancją:** zwarte
  nagłówki, wymiana list ofert zamiast ślepego wysyłania, ograniczone
  rozgłaszanie.
- Zakres wersji 0.1: format bundle, tożsamość i adresacja, wymiana między
  sąsiadami, routing, rozgłaszanie, przechowywanie. Usługi (poczta, czat,
  strony, synchronizacja) opisuje 05-uslugi.md.

## 2. Tożsamość i adresacja

### 2.1 Węzeł

- Każdy węzeł ma parę kluczy **Ed25519**, generowaną przy pierwszym
  uruchomieniu.
- `NodeID` = pierwsze **8 bajtów** SHA-256(klucz publiczny). Jest to adres
  węzła w L3; ten sam identyfikator trafia do TLV `NODE_ID` w beaconach L2.
- Węzeł ma też **nazwę**: znak wywoławczy operatora z SSID (np. `SP5XYZ-1`),
  ogłaszaną w `NA` (§7.1). Znak w L2 identyfikuje stację nadawczą zgodnie
  z przepisami. Nazwa w L3 służy ludziom i katalogowi usług.

### 2.2 Rodzaje adresu docelowego (`dst_kind`)

| Wartość | Rodzaj | `dst` (8 B) | Przykład użycia |
|---|---|---|---|
| 0 | węzeł | `NodeID` | poczta, odpowiedź na żądanie strony |
| 1 | grupa / temat | pierwsze 8 B SHA-256(`"topic:" + nazwa`) | pokój czatu, kanał biuletynów |
| 2 | region | prefiks lokatora Maidenhead w ASCII, dopełniony zerami (`KO`, `KO02`) | ogłoszenia lokalne |
| 3 | wszyscy | 0 | ogłoszenia węzłów (`NA`) |

Adresy użytkowników (`jan@SP5XYZ-1`) rozwiązuje się na `NodeID` przez katalog
(`NA` i usługa katalogowa w 05-uslugi.md).

### 2.3 Zaufanie do kluczy

Wersja 0.1 stosuje **TOFU** (trust on first use): pierwsze zweryfikowane
`NA` wiąże nazwę z kluczem. Późniejsze `NA` z tą samą nazwą i innym kluczem
oznacza się jako konflikt i nie zastępuje wiązania automatycznie. Łańcuch
poświadczeń (np. podpisy klubów lub koordynatorów) to otwarta decyzja (§12).

## 3. Format bundle

Wszystkie pola wielobajtowe w kolejności big-endian; `varint` według
00-przeglad.md §4.

```
 Bajt  Pole
 0     ver:4  type:4          ver = 0; type: 0 dane, 1 sterowanie, 2 raport
 1     flags
 2     prio:2 hop_limit:6
 3     dst_kind:4 res:4
 4–11  src        NodeID nadawcy
 12–15 created    sekundy od 2024-01-01T00:00:00Z (u32)
 16–17 seq        licznik nadawcy w obrębie tej samej sekundy (u16)
 18–25 dst        8 B (dla dst_kind = 3 same zera)
 …     lifetime   varint, sekundy od `created`
 …     age        varint, sekundy spędzone w sieci (pole zmienne)
 …     service    varint, numer usługi
 …     [dict]     1 B, identyfikator słownika kompresji (gdy COMPRESSED)
 …     [pubkey]   32 B, klucz publiczny nadawcy (gdy KEY_INCLUDED)
 …     len        varint, długość ładunku
 …     payload
 …     [sig]      64 B, podpis Ed25519 (gdy SIGNED)
```

### 3.1 Flagi

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 7 | `SIGNED` | Na końcu podpis nadawcy |
| 6 | `KEY_INCLUDED` | Bundle zawiera klucz publiczny nadawcy |
| 5 | `CUSTODY` | Żądanie przekazania odpowiedzialności (§5.4) |
| 4 | `REPORT` | Żądanie raportu doręczenia do nadawcy |
| 3 | `COMPRESSED` | Ładunek skompresowany zstd ze słownikiem `dict` |
| 2–0 | — | Zarezerwowane |

### 3.2 Pola zmienne i podpis

- `hop_limit` i `age` zmieniają się w drodze: każdy węzeł zmniejsza
  `hop_limit` o 1 i dodaje do `age` czas przechowywania (zaokrąglony w górę
  do pełnych sekund) oraz 1 s za każdy skok.
- Podpis obejmuje cały bundle od bajtu 0 do końca ładunku, z polami
  `hop_limit` = 0 i `age` = 0 (zakodowanym jako jeden bajt 0x00).
- Bundle typu sterującego z `dst_kind` 2 lub 3 (rozgłaszane) **MUSI** być
  podpisany. Pozostałe POWINNY być podpisane; węzeł MOŻE odmówić przyjęcia
  niepodpisanych bundle od nieznanych nadawców.
- Weryfikacja: klucz z `KEY_INCLUDED`, a gdy go brak, z pamięci `NA`.
  Gdy klucz jest nieznany, bundle oznacza się jako niezweryfikowany i można
  go przekazać dalej, ale usługi decydują, czy go pokazać.

### 3.3 Identyfikator i wygasanie

- `BundleID` = `src` ‖ `created` ‖ `seq` (14 B). Krótki identyfikator w listach
  ofert: `ShortID` = pierwsze 8 B SHA-256(`BundleID`).
- Bundle wygasa, gdy `age ≥ lifetime`; nie wymaga to synchronizacji zegarów
  między węzłami. Pole `created` służy tylko do identyfikacji i wyświetlania.
- Maksymalny rozmiar bundle: 65535 B (limit rekordu L2). Większe obiekty
  dzieli warstwa usług (obiekty adresowane treścią, 05-uslugi.md).

### 3.4 Priorytety

| `prio` | Klasa | Przykłady |
|---|---|---|
| 3 | ratunkowy | wezwania pomocy, komunikaty służb |
| 2 | pilny | poczta oznaczona jako pilna, sterowanie siecią |
| 1 | zwykły | poczta, czat, żądania stron |
| 0 | masowy | synchronizacja, duże pliki, biuletyny |

Węzeł wysyła bundle w kolejności priorytetu, a w obrębie klasy od najstarszego.
Klasa 3 MOŻE być nadawana w każdej turze przed innymi danymi.

### 3.5 Numery usług (`service`)

| Zakres | Przeznaczenie |
|---|---|
| 0 | Sterowanie siecią (bundle `type = 1`) |
| 1 | Raporty (bundle `type = 2`) |
| 2–15 | Zarezerwowane dla L3 |
| 16–1023 | Usługi standardowe (05-uslugi.md) |
| 1024+ | Eksperymentalne i prywatne |

## 4. Warstwy zbieżności (interfejsy)

Węzeł może mieć wiele interfejsów jednocześnie (np. modem KF, modem VHF
i internet). Każdy dostarcza tę samą usługę: przekazanie rekordu `proto = 0x02`
do sąsiada.

| Interfejs | Transport | Uwagi |
|---|---|---|
| **Sesja radiowa** | Port danych modemu w trybie RECORD (03-host-api.md §4.2) | Wymiana kontaktowa (§5) |
| **Datagram radiowy** | Port datagramów, `proto = 0x02` | Rozgłaszanie (§8), małe bundle bez potwierdzeń |
| **TCP/IP** | Połączenie TCP, port 8520, rekordy jak w L2 | Gdy jest dostęp do internetu lub sieci lokalnej; dozwolony TLS poza pasmami amatorskimi |
| **Nośnik** | Plik `.h2kb`: nagłówek `H2KB` + wersja (1 B), potem rekordy | Przenoszenie danych na pendrive („sneakernet”) |

## 5. Wymiana z sąsiadem (kontakt)

Kontakt to jedna sesja L2 (lub połączenie TCP) między dwoma węzłami.

### 5.1 Przebieg

```
 A (inicjator)                                       B
   │ HELLO                                           │
   │ ──────────────────────────────────────────────► │
   │                                          HELLO  │
   │ ◄────────────────────────────────────────────── │
   │ LS_DIGEST ⇄ LS_DIGEST, LS_REQ ⇄ LSA / NA        │  aktualizacja topologii
   │ OFFER [ShortID, prio, len] ...                  │
   │ ──────────────────────────────────────────────► │
   │                                  WANT [ShortID] │
   │ ◄────────────────────────────────────────────── │
   │ bundle, bundle, ...                             │
   │ ──────────────────────────────────────────────► │
   │                          CUSTODY_ACK [BundleID] │
   │ ◄────────────────────────────────────────────── │
   │          (to samo w drugą stronę po zmianie tury)│
   │ DONE ⇄ DONE  →  rozłączenie L2                  │
```

- Strony wysyłają sobie wiadomości niezależnie. Kolejność wynika z tur L2,
  a nie z zależności protokołu (np. B może wysłać `OFFER` przed otrzymaniem
  `WANT` od A).
- `OFFER` wysyła się porcjami: najpierw bundle o najwyższym priorytecie.
  Odbiorca odpowiada `WANT` z listą brakujących; bundle, które już ma
  lub które wygasły, pomija.
- Kontakt kończy się, gdy obie strony wysłały `DONE` albo minął limit czasu
  kontaktu (`T_contact`, domyślnie KF 10 min, VHF 5 min), co chroni kanał
  przed zawłaszczeniem.

### 5.2 Kiedy inicjować kontakt

Węzeł nawiązuje sesję z sąsiadem, gdy spełniony jest co najmniej jeden warunek:
- w kolejce do tego sąsiada jest bundle klasy ≥ 2,
- rozmiar kolejki przekracza `Q_min` (domyślnie 2 KB KF, 512 B VHF),
- najstarszy bundle w kolejce czeka dłużej niż `T_flush` (domyślnie 30 min KF,
  5 min VHF),
- rozpoczęło się zaplanowane okno kontaktu (§6.3).

Przed nawiązaniem węzeł MUSI odczekać losowo 0–`T_backoff` od ostatniego
zakończonego kontaktu na tym kanale (domyślnie 30 s), żeby inne stacje
też miały dostęp.

### 5.3 Wybór bundle do wysłania

Sąsiadowi oferuje się bundle, dla których jest on następnym skokiem według
§6.4, oraz bundle rozgłaszane (`dst_kind` 1–3), których sąsiad jeszcze nie
otrzymał od tego węzła.

### 5.4 Przekazanie odpowiedzialności (custody)

- Dla bundle z flagą `CUSTODY` odbiorca po zapisaniu go w trwałej pamięci
  wysyła `CUSTODY_ACK`. Od tej chwili to on odpowiada za dalsze doręczenie,
  a nadawca MOŻE usunąć swoją kopię.
- Bez `CUSTODY_ACK` nadawca zachowuje bundle i spróbuje ponownie
  (tą samą lub inną trasą) do czasu wygaśnięcia.
- Odbiorca MOŻE odmówić przyjęcia (`CUSTODY_REJ` z przyczyną: brak miejsca,
  brak trasy, polityka), co pozwala nadawcy wybrać inną drogę.

## 6. Routing

### 6.1 Metryka

Koszt łącza `c` to oczekiwany czas antenowy w milisekundach potrzebny do
przesłania 1 KB, liczony z pomiarów L2 (`!LINK`):

```
c = 8192 / (rate_bps × p_ok) × 1000  +  narzut_sesji / 8
```

gdzie `p_ok` to udział poprawnych bloków, a `narzut_sesji` to średni czas
nawiązania i zamknięcia sesji w ms, rozłożony umownie na 8 KB danych.
Wartości wygładza się średnią wykładniczą (α = 0,2).

Dla łączy dostępnych tylko w oknach (KF wg harmonogramu) do kosztu ścieżki
dodaje się **oczekiwany czas do najbliższego okna** w momencie wyznaczania
trasy.

### 6.2 Stan łącza w regionie (link-state)

- Każdy węzeł rozgłasza `LSA` (§7.2): listę sąsiadów z kosztem i interfejsem.
- `LSA` rozchodzi się z `hop_limit = H_ls` (domyślnie 6), więc obejmuje
  „region” wokół węzła (w praktyce gęstszą sieć VHF/UHF).
- `LSA` wysyła się po zmianie kosztu o więcej niż 30 %, po pojawieniu się
  lub zniknięciu sąsiada, oraz nie rzadziej niż co `T_lsa` (domyślnie 6 h).
- Sąsiada uznaje się za utraconego po 3 nieudanych próbach kontaktu albo
  po braku beaconu i kontaktu przez `T_neigh` (domyślnie 24 h KF, 2 h VHF).

### 6.3 Trasy poza regionem i harmonogramy

- Węzły z łączem dalekiego zasięgu (KF, internet) ogłaszają podsumowania
  osiągalności (`ROUTES`, §7.3): regiony i węzły spoza własnego regionu
  z kosztem. Podsumowania wymienia się tylko z sąsiadami (wektor odległości)
  i nie są rozgłaszane dalej, niż wynika z ich `hop_limit`.
- `NA` może zawierać **harmonogram dostępności** (np. „KF 7,045 MHz,
  18:00–20:00 UTC, codziennie”). Węzły planujące trasę uwzględniają te okna
  przy liczeniu kosztu (§6.1).

### 6.4 Wybór następnego skoku

1. `dst` to własny `NodeID` lub subskrybowany temat → doręczenie do usługi.
2. `dst` jest w bazie link-state regionu → algorytm Dijkstry, minimalny
   łączny koszt z uwzględnieniem okien.
3. `dst` jest w podsumowaniach `ROUTES` (węzeł lub jego region z `NA`) →
   następny skok w stronę bramy o najniższym koszcie.
4. Brak trasy → bundle czeka w pamięci do czasu pojawienia się trasy
   lub wygaśnięcia. Dla klasy 3 węzeł stosuje **spray-and-wait**:
   przekazuje kopie do najwyżej `L = 4` różnych sąsiadów, którzy dalej
   czekają na trasę.
5. Bundle z `hop_limit = 0` lub po wygaśnięciu jest usuwany; przy fladze
   `REPORT` węzeł wysyła raport `deleted`.

## 7. Wiadomości sterujące

Ładunek bundle `type = 1`, `service = 0` to mapa **CBOR** (RFC 8949)
z kluczami całkowitymi, kodowana deterministycznie (RFC 8949 §4.2).
Klucz `0` zawsze oznacza typ wiadomości.

| Typ | Nazwa | Zasięg | Podpis |
|---|---|---|---|
| 1 | `HELLO` | sąsiad | zalecany |
| 2 | `OFFER` | sąsiad | — |
| 3 | `WANT` | sąsiad | — |
| 4 | `CUSTODY_ACK` | sąsiad | — |
| 5 | `CUSTODY_REJ` | sąsiad | — |
| 6 | `DONE` | sąsiad | — |
| 7 | `LS_DIGEST` | sąsiad | — |
| 8 | `LS_REQ` | sąsiad | — |
| 16 | `NA` | cała sieć | wymagany |
| 17 | `LSA` | region (`H_ls`) | wymagany |
| 18 | `ROUTES` | sąsiad | wymagany |

Wiadomości „sąsiad” mają `dst_kind = 0` (`NodeID` sąsiada) i `hop_limit = 1`.

### 7.1 `NA` — ogłoszenie węzła

| Klucz | Pole | Typ |
|---|---|---|
| 1 | `seq` (rośnie przy każdej zmianie) | uint |
| 2 | Nazwa węzła (np. `SP5XYZ-1`) | tekst |
| 3 | Lokator Maidenhead | tekst |
| 4 | Lista usług: `[service, wersja]` | tablica |
| 5 | Interfejsy: `[rodzaj, profil, częstotliwość_kHz, harmonogram]` | tablica |
| 6 | Opis (krótki tekst dla ludzi) | tekst |
| 7 | Pojemność pamięci na cudze bundle (KB) | uint |
| 8 | Subskrybowane tematy (pierwsze 8 B SHA-256 nazwy tematu, 05-uslugi.md §5) | tablica |
| 9 | Przechowywane zbiory SYNC: `[DsID, liczba_elementów]` (05-uslugi.md §7.4) | tablica |

`NA` wysyła się z `KEY_INCLUDED`, `dst_kind = 3`, `prio = 0`, przy zmianie
i nie częściej niż co 24 h (odświeżenie). Węzły pamiętają najnowsze `NA`
każdego węzła (wg `seq`) i przekazują je dalej przy kontaktach.

Harmonogram: `[dni_tygodnia_maska, start_min_UTC, czas_min]`, np.
`[0x7F, 1080, 120]` = codziennie 18:00–20:00 UTC.

### 7.2 `LSA` — stan łączy

| Klucz | Pole |
|---|---|
| 1 | `seq` |
| 2 | Sąsiedzi: `[NodeID, rodzaj_interfejsu, koszt_ms_per_KB, dostępność_%]` |

### 7.3 `ROUTES` — podsumowanie osiągalności

| Klucz | Pole |
|---|---|
| 1 | `seq` |
| 2 | Wpisy: `[dst_kind, dst, koszt, liczba_skoków]` (tylko `dst_kind` 0 i 2) |

### 7.4 Wiadomości kontaktu

| Typ | Pola (klucz: znaczenie) |
|---|---|
| `HELLO` | 1: wersja L3, 2: lista obsługiwanych usług, 3: wolne miejsce (KB), 4: czas UTC (s od 2024-01-01; tylko informacyjnie), 5: flagi (bit0 = węzeł bramowy) |
| `OFFER` | 1: lista `[ShortID, prio, len]` |
| `WANT` | 1: lista `ShortID` |
| `CUSTODY_ACK` | 1: lista `BundleID` |
| `CUSTODY_REJ` | 1: `BundleID`, 2: przyczyna (1 brak miejsca, 2 brak trasy, 3 polityka, 4 błędny podpis) |
| `DONE` | brak pól |
| `LS_DIGEST` | 1: lista `[NodeID, seq_NA, seq_LSA]` znanych węzłów |
| `LS_REQ` | 1: lista `[NodeID, 0=NA / 1=LSA]` do przesłania |

## 8. Rozgłaszanie przez datagramy

Małe bundle (≤ 2 KB na KF, ≤ 8 KB na FM) adresowane do tematu, regionu lub
wszystkich MOGĄ być nadawane jako datagramy UI, bez sesji:

- Węzeł, który odebrał nowy bundle rozgłaszany z `hop_limit > 0`, planuje
  jego retransmisję po losowym czasie `0–T_rb` (domyślnie 10 s VHF, 60 s KF).
- Jeśli w tym czasie usłyszy ten sam bundle (`BundleID`) od co najmniej
  `K_rb = 2` innych stacji, rezygnuje z retransmisji (tłumienie w stylu Trickle).
- Bundle do regionu retransmitują tylko węzły, których lokator zaczyna się
  od prefiksu regionu.
- Odebrane datagramy rejestruje się w pamięci duplikatów, więc późniejszy
  kontakt sesyjny nie przesyła ich ponownie.

## 9. Raporty

Bundle `type = 2`, `service = 1`, ładunek CBOR:

| Klucz | Pole |
|---|---|
| 1 | `BundleID`, którego dotyczy raport |
| 2 | Status: 1 przyjęty (custody), 2 doręczony, 3 usunięty |
| 3 | Przyczyna usunięcia: 1 wygasł, 2 `hop_limit`, 3 brak miejsca, 4 błędny podpis |
| 4 | Czas zdarzenia (s od 2024-01-01) |

Raport wysyła się do `src` oryginału z `prio` nie wyższym niż oryginał
i `lifetime` równym pozostałemu czasowi życia oryginału. Raporty o raportach
są zabronione.

## 10. Przechowywanie

- Węzeł ma limit pamięci na cudze bundle (`NA` klucz 7). Własne bundle i te
  adresowane do węzła nie liczą się do limitu.
- Przy braku miejsca usuwa się kolejno: wygasłe; klasy 0 najstarsze;
  klasy 1 najstarsze. Klasy 2–3 nie usuwa się, tylko odmawia przyjęcia
  nowych (`CUSTODY_REJ 1`).
- Sprawiedliwość: jeden nadawca (`src`) MOŻE zajmować najwyżej 25 % limitu.
- Pamięć duplikatów (`BundleID` odebranych bundle) przechowuje się do
  wygaśnięcia ich `lifetime`, najwyżej 30 dni; dopuszczalny jest filtr Blooma
  z prawdopodobieństwem fałszywego trafienia ≤ 10⁻⁶.

## 11. Parametry (domyślne, *tymczasowe*)

| Parametr | KF | VHF/UHF | Opis |
|---|---|---|---|
| `hop_limit` (dane) | 16 | 16 | Wartość początkowa dla zwykłych bundle |
| `H_ls` | 6 | 6 | Zasięg `LSA` |
| `T_contact` | 10 min | 5 min | Maks. czas kontaktu |
| `T_backoff` | 30 s | 30 s | Odstęp między kontaktami na kanale |
| `Q_min` | 2 KB | 512 B | Próg kolejki do nawiązania kontaktu |
| `T_flush` | 30 min | 5 min | Maks. czekanie najstarszego bundle |
| `T_lsa` | 6 h | 6 h | Odświeżanie `LSA` |
| `T_neigh` | 24 h | 2 h | Utrata sąsiada |
| `T_rb` | 60 s | 10 s | Okno retransmisji rozgłoszeń |
| `K_rb` | 2 | 2 | Próg tłumienia rozgłoszeń |
| `lifetime` (domyślny) | 7 dni | 7 dni | Zwykłe bundle |

## 12. Otwarte decyzje

1. **Zaufanie do nazw:** czy wprowadzić poświadczenia (np. klub lub
   koordynator podpisuje wiązanie znak ↔ klucz), czy zostać przy TOFU.
2. **Ruch przez bramy internetowe:** przepisy o ruchu „w imieniu osób
   trzecich” mogą ograniczać przekazywanie wiadomości od osób bez
   uprawnień; brama może potrzebować białej listy.
3. **Fragmentacja w L3** (bundle > 64 KB) czy wyłącznie w warstwie usług.
   Szkic zakłada warstwę usług.
4. **Routing według harmonogramów** (pełne contact graph routing) czy
   uproszczony koszt z oczekiwaniem na okno, jak w §6.1.
5. **Rozmiar `NodeID`:** 8 B wystarcza przy losowych kluczach, ale celowe
   podszycie wymaga 2⁶⁴ prób na znalezienie klucza o danym `NodeID`.
   Przy wymaganiu podpisów i TOFU to wystarcza; do rozważenia 12 B.
