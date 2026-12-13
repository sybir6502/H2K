# H2K — usługi (szkic 0.1)

## 1. Elementy wspólne

### 1.1 Numery usług

| `service` | Nazwa | Rozdział |
|---|---|---|
| 16 | `DIR` — katalog | §3 |
| 17 | `MAIL` — poczta | §4 |
| 18 | `CHAT` — czat | §5 |
| 19 | `PAGE` — strony i aplikacje | §6 |
| 20 | `OBJ` — obiekty (pliki, obrazy) | §2 |
| 21 | `SYNC` — synchronizacja zbiorów danych | §7 |
| 22 | `POS` — pozycja i telemetria | §8 |
| 23 | `ALERT` — komunikaty alarmowe | §9 |

### 1.2 Kodowanie

- Ładunek bundle każdej usługi to mapa **CBOR** z kluczami całkowitymi,
  kodowana deterministycznie. Klucz `0` = typ wiadomości w obrębie usługi.
- Czas: sekundy od 2024-01-01T00:00:00Z (*czas H2K*), jak w L3.
- Teksty w UTF-8. Treści dla ludzi w formacie H2K Markdown (§6.2).
- Wzorzec **żądanie–odpowiedź**: żądanie zawiera `req_id` (u32, losowy),
  odpowiedź go powtarza. Odpowiedź może przyjść po minutach lub godzinach;
  klient nie powinien zakładać, że czeka na nią użytkownik przed ekranem.

### 1.3 Użytkownicy

- Użytkownik ma konto na swoim **węźle macierzystym**; adres: `nazwa@WĘZEŁ`,
  np. `jan@SP5XYZ-1`. `WĘZEŁ` to nazwa z `NA` albo `NodeID` zapisany
  szesnastkowo.
- Węzeł podpisuje bundle swoim kluczem (L3). Użytkownik MOŻE mieć własny
  klucz Ed25519 i podpisywać treść (np. pocztę) — wtedy podpis jest częścią
  ładunku i przetrwa przekazywanie treści między usługami (np. do `SYNC`).
- Nadawanie w pasmach amatorskich zawsze odbywa się pod znakiem operatora
  węzła; konta użytkowników bez uprawnień to zagadnienie przepisów (§11).

### 1.4 Słowniki kompresji

| `dict` | Zawartość |
|---|---|
| 0 | brak słownika (zwykły zstd) |
| 1 | tekst PL/EN i Markdown |
| 2 | poczta (nagłówki CBOR, typowe frazy) |
| 3 | wiadomości sterujące i czat |
| 4–127 | zarezerwowane dla przyszłych słowników standardowych |
| 128–255 | słowniki lokalne/eksperymentalne |

Słowniki są publikowane w repozytorium specyfikacji (`dict/`) i niezmienne;
nowa wersja dostaje nowy numer. Węzeł kompresuje ładunek tylko wtedy,
gdy daje to zysk co najmniej 10 %.

## 2. `OBJ` — obiekty adresowane treścią

Służy do przenoszenia dużych danych (załączniki, obrazy, pliki, zbiory
stron) niezależnie od bundle, które je wskazują.

- `ObjID` = pierwsze **16 B** SHA-256 zawartości.
- Obiekty większe niż 32 KB dzieli się na **fragmenty** po 32 KB
  (ostatni krótszy). Obiekt nadrzędny to **manifest**:

| Klucz | Pole |
|---|---|
| 1 | Całkowity rozmiar (B) |
| 2 | Rozmiar fragmentu (B) |
| 3 | Lista `ObjID` fragmentów |
| 4 | Typ MIME |
| 5 | Nazwa pliku (opcjonalnie) |

| Typ | Wiadomość | Pola |
|---|---|---|
| 1 | `GET` | 1: `req_id`, 2: `ObjID`, 3: lista indeksów fragmentów (puste = wszystkie) |
| 2 | `DATA` | 1: `req_id`, 2: `ObjID`, 3: indeks fragmentu (−1 = cały obiekt / manifest), 4: dane |
| 3 | `MISSING` | 1: `req_id`, 2: `ObjID` |

- Każdy węzeł, który ma obiekt (lub fragment), MOŻE odpowiedzieć na `GET`
  przechodzący przez niego. Odbiorca sprawdza zgodność skrótu,
  więc pochodzenie danych nie ma znaczenia dla integralności.
- Odpowiedzi `DATA` mają `prio = 0`, chyba że żądanie ma wyższy priorytet.
- Lokalna dystrybucja jednego obiektu do wielu stacji na VHF/UHF POWINNA
  używać ramek `FOUNTAIN` warstwy łącza (02-lacze.md §10), z `obj_id`
  równym pierwszym 8 B `ObjID`.

## 3. `DIR` — katalog

Katalog to zbiór danych `SYNC` (§7) typu `MAP` o nazwie `dir/<region>`
(np. `dir/KO02`) z rekordami:

| Rodzaj | Klucz rekordu | Wartość |
|---|---|---|
| `user` | `jan@SP5XYZ-1` | 1: imię/opis, 2: znak wywoławczy (jeśli ma), 3: klucz publiczny użytkownika, 4: preferowany priorytet poczty |
| `site` | `h2k://SP5XYZ-1/` | 1: tytuł, 2: opis, 3: słowa kluczowe, 4: rozmiar witryny (KB) |
| `room` | nazwa pokoju czatu | 1: opis, 2: region, 3: moderatorzy |

Rekord może opublikować tylko węzeł, którego dotyczy (podpis autora
w elemencie `SYNC` musi pochodzić od węzła z nazwy w kluczu). Dodatkowo:

| Typ | Wiadomość | Pola |
|---|---|---|
| 1 | `LOOKUP` | 1: `req_id`, 2: rodzaj, 3: wzorzec (prefiks lub słowa) |
| 2 | `RESULT` | 1: `req_id`, 2: lista rekordów (maks. 20) |

`LOOKUP` służy do zapytań poza własnym regionem; wysyła się go do węzła,
który w `NA` ogłasza usługę `DIR`.

## 4. `MAIL` — poczta

### 4.1 Wiadomość (typ 1, `MSG`)

| Klucz | Pole |
|---|---|
| 1 | `msg_id` (16 B, losowy) |
| 2 | Nadawca (`jan@SP5XYZ-1`) |
| 3 | Odbiorcy „Do” (lista adresów) |
| 4 | Odbiorcy „DW” (lista) |
| 5 | Temat |
| 6 | Czas H2K utworzenia |
| 7 | Treść (H2K Markdown lub zwykły tekst) |
| 8 | Załączniki: lista `{1: nazwa, 2: MIME, 3: rozmiar, 4: dane}` lub `{…, 5: ObjID}` |
| 9 | `msg_id` wiadomości, na którą to odpowiedź |
| 10 | Podpis użytkownika (Ed25519 nad mapą bez klucza 10) |

### 4.2 Doręczanie

- Węzeł nadawcy tworzy **jeden bundle na każdy węzeł docelowy**, z pełną listą
  odbiorców w treści (do wyświetlenia), `CUSTODY` i `REPORT` ustawionymi.
- Załączniki ≤ `inline_max` (domyślnie 8 KB KF, 32 KB VHF) są w treści;
  większe jako `ObjID`. Węzeł odbiorcy pobiera je przez `OBJ` dopiero
  na żądanie użytkownika albo automatycznie według jego ustawień
  (oszczędność czasu antenowego na KF).
- Nieznany odbiorca na węźle docelowym: węzeł odsyła `BOUNCE` (typ 2:
  1: `msg_id`, 2: lista adresów, 3: przyczyna: 1 brak konta, 2 skrzynka
  pełna, 3 odmowa).
- Potwierdzenie przeczytania (typ 3 `READ`: 1: `msg_id`) jest opcjonalne
  i wyłącznie na życzenie odbiorcy.

### 4.3 Bramy

- **Internet (SMTP):** węzeł z dostępem do internetu ogłasza usługę `MAIL`
  z flagą bramy. Adres zewnętrzny (`ktos@example.com`) jest kierowany
  do bramy o najniższym koszcie. Brama POWINNA prowadzić białą listę
  nadawców i adresów (przepisy o ruchu osób trzecich, ochrona przed spamem).
- **Winlink:** opcjonalny most (węzeł działający jednocześnie jako klient
  Winlink), poza zakresem tej wersji.
- **Dostęp lokalny:** węzeł MOŻE wystawiać IMAP/SMTP tylko na sieci lokalnej,
  żeby korzystać ze zwykłych programów pocztowych.

## 5. `CHAT` — czat

- **Pokój** = temat L3 `chat:<nazwa>` (`dst_kind = 1`). Pokoje lokalne
  (`chat:KO02/ogolny`) rozchodzą się w regionie, pokoje globalne między
  regionami tylko przez węzły, które je subskrybują (`NA` klucz 8).
- **Wiadomość prywatna** = bundle do węzła odbiorcy z adresem użytkownika
  w treści.

| Klucz | Pole wiadomości (typ 1, `MSG`) |
|---|---|
| 1 | `msg_id` (8 B) |
| 2 | Pokój (tekst) lub adres odbiorcy prywatnego |
| 3 | Autor (`jan@SP5XYZ-1`) |
| 4 | Czas H2K |
| 5 | Tekst (maks. 500 B, Markdown w linii: pogrubienie, kursywa, linki) |
| 6 | Odpowiedź na `msg_id` |

- Na VHF/UHF wiadomości pokojowe wysyła się datagramami (04-siec.md §8);
  na KF zbiera się je i przekazuje w kontaktach.
- **Historia:** każdy pokój ma zbiór `SYNC` typu `LOG` o nazwie
  `chat/<pokój>/<RRRR-MM>`. Węzeł, który był niedostępny, uzupełnia
  brakujące wiadomości przez rekonsyliację, bez ponownego wysyłania całości.
- Obecność (kto jest „online”) nie jest przesyłana przez radio w wersji 0.1.

## 6. `PAGE` — strony i proste aplikacje

### 6.1 Adresy

```
h2k://SP5XYZ-1/pogoda/dzisiaj.md?region=KO02
h2k://a1b2c3d4e5f60718/
```

Host to nazwa węzła lub `NodeID` (16 znaków szesnastkowych). Ścieżka
zakończona `/` oznacza `index.md`. Linki względne są dozwolone.

### 6.2 H2K Markdown

Podzbiór CommonMark z rozszerzeniami GFM:
- nagłówki, akapity, wyróżnienia, listy (także zadań), cytaty, bloki kodu,
  tabele, linie poziome, linki `h2k://` i względne;
- obrazy `![opis](obraz.avif)` — **nie pobierane automatycznie**; klient
  pokazuje opis i rozmiar, a pobiera obraz na żądanie (lub automatycznie
  przy łączu szybszym niż próg ustawiony przez użytkownika);
- **zakazane:** surowy HTML, skrypty, zasoby spoza `h2k://`;
- rozszerzenie: **formularze** w bloku ` ```form `:

````
```form
action: /ogloszenia/dodaj
- text     name=tytul      label="Tytuł"     max=60 required
- textarea name=tresc      label="Treść"     max=1000
- select   name=kategoria  label="Kategoria" options="woda,żywność,leki,inne"
- number   name=ilosc      label="Ilość"     min=0 max=1000
- submit   label="Wyślij"
```
````

Typy pól: `text`, `textarea`, `number`, `select`, `checkbox`, `date`,
`locator`, `hidden`, `submit`. Klient sprawdza ograniczenia przed wysłaniem.

### 6.3 Wiadomości

| Typ | Wiadomość | Pola |
|---|---|---|
| 1 | `GET` | 1: `req_id`, 2: ścieżka, 3: zapytanie (mapa), 4: `ObjID` wersji w pamięci klienta (opcjonalnie) |
| 2 | `POST` | 1: `req_id`, 2: ścieżka `action`, 3: pola formularza (mapa), 4: autor (`jan@SP5XYZ-1`) |
| 3 | `RESP` | 1: `req_id`, 2: status, 3: MIME, 4: treść lub 5: `ObjID` + 6: rozmiar, 7: `ObjID` tej wersji, 8: `max_age` (s), 9: `ObjID` wersji bazowej delty |
| 4 | `CACHED` | 1: `req_id`, 2: oryginalny bundle `RESP` (bajty) |

Statusy: 200 OK, 202 przyjęto do przetworzenia (formularz w kolejce),
304 bez zmian, 400 błędne żądanie, 403 brak dostępu, 404 brak, 413 za duże,
429 zbyt wiele żądań, 500 błąd aplikacji.

### 6.4 Oszczędzanie łącza

- **Wersje i delty:** klient podaje w `GET` wersję, którą ma. Serwer odpowiada
  `304` albo przesyła nową wersję skompresowaną zstd z **poprzednią wersją
  jako słownikiem** (tryb *patch-from*; pole 9 wskazuje bazę). Drobne zmiany
  na stronie kosztują wtedy kilkadziesiąt bajtów.
- **Pamięć podręczna w sieci:** węzeł pośredni MOŻE zapamiętać `RESP`
  (podpisany przez serwer) i odpowiedzieć na późniejszy `GET` tej samej
  ścieżki wiadomością `CACHED`, jeśli `age` odpowiedzi < `max_age`.
  Podpis oryginału pozwala klientowi zweryfikować autentyczność.
- **Lustra witryn:** właściciel MOŻE publikować witrynę jako zbiór `SYNC`
  `site/<węzeł>` (typ `SINGLE`, §7.2). Węzły subskrybujące mają wtedy
  całą witrynę lokalnie i odpowiadają na `GET` bez ruchu przez KF.

### 6.5 Aplikacje na węźle

Aplikacja to lokalna usługa HTTP przypisana do prefiksu ścieżki
w konfiguracji węzła, np. `/ogloszenia/ → http://127.0.0.1:9101/`.

- Węzeł zamienia `GET`/`POST` na żądanie HTTP z nagłówkami
  `X-H2K-From-Node`, `X-H2K-From-User`, `X-H2K-Verified` (`1`, gdy podpis
  bundle zweryfikowano).
- Aplikacja zwraca `text/markdown` (lub inny typ dozwolony w `RESP`)
  oraz opcjonalnie `Cache-Control: max-age=…`.
- Dzięki temu aplikację można napisać w dowolnym języku jako zwykły serwis
  WWW bez znajomości protokołu H2K.

## 7. `SYNC` — synchronizacja zbiorów danych

### 7.1 Zbiór i elementy

- **Zbiór** ma nazwę (np. `board/KO02/ogloszenia`) i identyfikator
  `DsID` = pierwsze 8 B SHA-256(`"ds:" + nazwa`).
- **Element** to niezmienny, podpisany rekord:

| Klucz | Pole |
|---|---|
| 1 | `DsID` |
| 2 | Autor (`NodeID`) |
| 3 | Czas H2K |
| 4 | Klucz (dla `MAP`; puste dla `LOG`) |
| 5 | Wartość (CBOR) |
| 6 | Usunięcie (true = nagrobek dla klucza) |
| 7 | Podpis autora (nad mapą bez klucza 7) |

- `ItemID` = pierwsze 16 B SHA-256(element w kodowaniu deterministycznym,
  z podpisem).

### 7.2 Typy zbiorów

| Typ | Semantyka | Przykłady |
|---|---|---|
| `LOG` | Zbiór rosnący: element raz dodany zostaje (do limitu retencji) | historia czatu, raporty, dziennik zdarzeń |
| `MAP` | Rejestr *last-writer-wins* dla każdego klucza; wygrywa wyższy czas, przy remisie wyższy `NodeID` | katalog, rejestr potrzeb i zasobów, tablica ogłoszeń |
| `SINGLE` | Jak `MAP`, ale przyjmowane są tylko elementy podpisane przez właściciela zbioru | witryna, biuletyn węzła |

Wszystkie trzy typy to CRDT: kolejność i powtórzenia odbioru nie zmieniają wyniku,
więc węzły mogą synchronizować się w dowolnej kolejności i z przerwami.
Element z czasem z przyszłości (> 1 h względem lokalnego zegara) odkłada się
do momentu, gdy przestanie być przyszły.

### 7.3 Rekonsyliacja zakresowa

Dwa węzły ustalają różnice w zbiorze bez wymiany pełnych list:

1. Elementy porządkuje się według (`czas`, `ItemID`).
2. **Odcisk zakresu** = pierwsze 12 B SHA-256( (suma `ItemID` jako liczb
   128-bitowych big-endian, mod 2¹²⁸) ‖ liczba elementów jako u32 ).
3. Inicjator wysyła `RECON` z odciskiem całego zbioru. Odbiorca porównuje:
   - zgodny → zakres uzgodniony;
   - niezgodny i zakres ma ≤ 32 elementy → odsyła listę `ItemID`;
   - niezgodny i większy → dzieli go na **16 podzakresów** i odsyła ich odciski.
4. Strony powtarzają krok 3, aż wszystkie zakresy są uzgodnione lub zamienione
   na listy. Brakujące elementy przesyła się wiadomością `ITEMS`.

Koszt rośnie z liczbą różnic, a nie z rozmiarem zbioru. Podział na 16
ogranicza liczbę tur, co ma znaczenie przy łączu half-duplex.

| Typ | Wiadomość | Pola |
|---|---|---|
| 1 | `RECON` | 1: `DsID`, 2: lista zakresów `[od, do, rodzaj, dane]`; rodzaj 0 = odcisk, 1 = lista `ItemID`, 2 = uzgodniony |
| 2 | `ITEMS` | 1: `DsID`, 2: lista elementów |
| 3 | `WANT_ITEMS` | 1: `DsID`, 2: lista `ItemID` |

Granice `od`/`do` to pary (`czas`, prefiks `ItemID` o długości potrzebnej
do rozróżnienia, maks. 16 B).

### 7.4 Kiedy i co synchronizować

- Węzeł ogłasza posiadane zbiory w `NA` (klucz 9). Synchronizacja z sąsiadem
  odbywa się w trakcie kontaktu (04-siec.md §5), **po** wymianie bundle,
  z `prio = 0` i `hop_limit = 1`.
- Zbiór ma **politykę retencji**: maks. wiek, liczba elementów, rozmiar.
  Element poza retencją usuwa się i nie bierze go pod uwagę przy odciskach
  (obie strony muszą stosować tę samą politykę, więc jest ona częścią
  definicji zbioru, publikowanej jako element `SINGLE` w zbiorze
  `meta/<DsID>`).
- Na KF węzeł synchronizuje tylko zbiory oznaczone przez operatora jako
  „dalekiego zasięgu”, żeby nie zużywać czasu antenowego na dane lokalne.

## 8. `POS` — pozycja i telemetria

| Klucz | Pole |
|---|---|
| 0 | Typ: 1 pozycja, 2 telemetria |
| 1 | Źródło (węzeł lub `użytkownik@węzeł`) |
| 2 | Czas H2K |
| 3 | Szerokość i długość geograficzna (int32, jednostka 10⁻⁶°) |
| 4 | Lokator (alternatywnie do 3) |
| 5 | Komentarz (maks. 80 B) |
| 6 | Pomiary: mapa `nazwa → [wartość, jednostka]` |

Wysyłane jako rozgłoszenie do regionu, nie częściej niż co 10 min na VHF
i 60 min na KF. Węzły MOGĄ zbierać je w zbiorze `LOG` `pos/<region>/<dzień>`.

## 9. `ALERT` — komunikaty alarmowe

| Klucz | Pole |
|---|---|
| 0 | Typ: 1 alarm, 2 odwołanie |
| 1 | `alert_id` (8 B) |
| 2 | Wydawca (`NodeID`) |
| 3 | Poziom: 1 informacja, 2 ostrzeżenie, 3 zagrożenie |
| 4 | Obszar: lista lokatorów lub `*` |
| 5 | Tytuł (maks. 80 B) |
| 6 | Treść (H2K Markdown, maks. 1 KB) |
| 7 | Ważny do (czas H2K) |

- Bundle z `prio = 3`, `dst_kind` 2 lub 3, **zawsze podpisany**.
- Klient wyróżnia alarm (dźwięk, okno) **tylko** dla wydawców z lokalnej
  listy zaufanych; pozostałe pokazuje zwyczajnie, oznaczone jako
  niezweryfikowane. To chroni przed fałszywymi alarmami.

## 10. Klient i interfejs użytkownika

Węzeł udostępnia na sieci lokalnej (domyślnie `http://127.0.0.1:8080`)
interfejs WWW: poczta, czat, przeglądarka `h2k://`, katalog, alarmy,
stan łączy i kolejek. Szczegóły lokalnego API węzła (JSON przez HTTP,
dla interfejsu i zewnętrznych programów) opisze osobny dokument.

## 11. Otwarte decyzje

1. **Użytkownicy bez uprawnień krótkofalarskich** (np. rodzina, służby):
   czy węzeł może nadawać ich treści, i na jakich warunkach (nadzór
   operatora, ograniczenie do sytuacji kryzysowych).
2. **Moderacja** pokoi i tablic: usuwanie treści w CRDT wymaga
   nagrobków podpisanych przez moderatorów, co trzeba dopisać do modelu
   uprawnień zbioru.
3. **Formularze:** czy wystarczy prosta składnia bloku `form`, czy potrzebna
   jest walidacja po stronie klienta bogatsza niż limity pól.
4. **Format obrazów:** AVIF (najlepsza kompresja) kontra WebP (prostsze
   dekodery na słabym sprzęcie).
5. **Wspólny rozmiar fragmentu `OBJ` i `FOUNTAIN`:** czy ujednolicić rozmiar
   fragmentu z blokiem kodu fontannowego.
