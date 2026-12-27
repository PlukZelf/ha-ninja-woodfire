# HA Ninja Woodfire — Claude Code Context

## Project doel
Lokale Home Assistant integratie voor de Ninja Woodfire Pro outdoor grill via BLE.
Geen cloud, geen Ninja account. GitHub: https://github.com/PlukZelf/ha-ninja-woodfire

## Omgeving
- HA Core 2026.6.4 / OS 18.0 / Supervisor 2026.06.2
- HA host: 192.168.10.100 (ARM64, aarch64-linux-musl)
- Apparaat MAC: (geredigeerd — zie lokale, gitignored `ENVIRONMENT.md`) | BLE naam: `NCEU<mac-hex>` (geredigeerd — zie `ENVIRONMENT.md`)
- Android testtelefoon: Pixel 7a (serienummer: zie `ENVIRONMENT.md`), USB debugging aan
- Mac dev: macOS 11, Python 3.13, Java 10

## GATT (bevestigd)
| Characteristic | UUID | Properties |
|---|---|---|
| Service | 0000fcbb-0000-1000-8000-00805f9b34fb | - |
| Write (b002) | 0000b002-0000-1000-8000-00805f9b34fb | write |
| Notify (b003) | 0000b003-0000-1000-8000-00805f9b34fb | notify |
| Indicate (b004) | 0000b004-0000-1000-8000-00805f9b34fb | indicate |

## BLE verbindingsflow (bevestigd via HCI log)
1. CCCD write 0x0002 naar handle 0x0017 → indications aan
2. Device → 20-byte indication (challenge met session ID)
3. App → 48-byte write naar b002 (auth response, encrypted)
4. Device → 20-byte indication (auth confirm)
5. App → 48-byte write naar b002 (state request)
6. Device → 20-byte indication (device state, encrypted)

## Encryptie status
- **Advertisement-kanaal: OPGELOST.** Statische AES-256-CBC met vaste key/IV,
  volledig gereverse-engineerd en byte-voor-byte geverifieerd tegen de `.so`.
  Pure-Python port draait in de integratie (`custom_components/ninja_woodfire/crypto.py`)
  — geen `.so` of emulator nodig bij eindgebruikers.
- **GATT-kanaal, sleutelmaterialen BEIDE richtingen volledig offline
  afgeleid EN live bevestigd (2026-08-26, avond, vervolgsessie).** App→device
  gebruikt `kdf(mac_raw)[4]`, device→app gebruikt `kdf(mac_raw)[3]` — dit
  gold al als hypothese, en is deze sessie voor het eerst **live bevestigd**:
  een Frida-hook rechtstreeks op decrypt_prim's KDF-aanroep leverde als
  input dezelfde rauwe MAC als de encrypt-kant, en de resulterende
  sleutel/IV matchten exact de live waargenomen decrypt-cipher-aanroep.
  Er is zelfs de volledige KDF-uitvoertabel (alle 6 slots, niet alleen 3/4)
  voor dit MAC-adres live gedumpt; slot 0 bleek de al langer bekende
  statische advertisement-sleutel — een mooie onafhankelijke bevestiging
  dat het dezelfde KDF-familie is. **Beide richtingen zijn nu volledig en
  bewezen offline berekenbaar vanaf alleen het MAC-adres — geen
  telefoon/Frida meer nodig voor sleutelmateriaal, in geen van beide
  richtingen.** Ook ontdekt: de JSON-envelope waarmee de app de native
  encrypt/GATT-laag aanstuurt (`{"cmd":"Connect"|"Send"|"Disconnect",
  "id":"<mac>","data":[...],"key":null}`), en — cryptografisch
  geverifieerd met een pure-Python AES-CBC-herberekening — de exacte
  plaintext-bytes van de eerste twee app→device-writes in een echte
  connect-cyclus. Tijdens diezelfde cyclus veranderde de temperatuur
  zichtbaar op de grill zelf terwijl de grill geen internet had en de
  cloud-property nog minutenlang de oude waarde toonde — sterke aanwijzing
  dat de grill lokaal (niet via cloud) is aangepast. **Herzien na een
  tweede databpunt (45°C en 90°C) en een Ghidra-decompilatie van
  encrypt_prim's aanroeper:** de twee writes die we tot nu toe gevangen
  hebben zijn zeer waarschijnlijk gewoon de vaste auth/connect-handshake
  (geen van de gedecompileerde aanroepers bevat een temp/cook-achtige
  stringreferentie; het byte-diff tussen de twee databpunten toont geen
  isoleerbaar temperatuurveld, wel een sessie-achtige nonce). De
  daadwerkelijke SetTemp-opdracht is dus vermoedelijk een DERDE,
  nog niet gevangen BT-write die na deze handshake verstuurd wordt.
  **Vervolg dezelfde avond — het plaintext-datamodel is nu wél bekend,
  zij het niet via de crypto maar via de eigen debug-logging van de app**
  (`grillcore::cook::api`, "BT COMMAND DEBUG"): een live temp-wijziging
  naar 40°C logde de volledige `BtGrillCommand`-struct in leesbare vorm
  (`bt_data_type: 10, mode: 7, woodfire: 0, temp: 40, seconds: 21600,
  probes: [...], skip_preheat: 0`) vlak vóór de regel `"sending cook
  command over bt"` — ondubbelzinnig bewijs dat er een toegewijd lokaal
  BLE-commandopad bestaat (zie de herziene KERNBEPERKING hieronder). Een
  systematische zoektocht naar deze exacte bytes in de twee al-bekende
  writes, getest voor vier temperaturen (40/45/90/55°C), vond geen
  letterlijke bytematch. **Definitief opgehelderd na een scherpe vraag van
  de gebruiker over de (te korte, ~10s) tijdlijn:** de volledige
  aanroepketen van `Cook.extSync` tot de fysieke `writeCharacteristic`-
  call is live getraceerd (`extSync` → `FUN_003939f0` → een van drie
  indirecte aanroepen → `FUN_00301c94`'s BT-callback-dispatch), en de
  daarbij uitgelezen 48-byte payload bleek **byte-voor-byte exact gelijk**
  aan de twee al bekende fysieke writes. **Er is bewezen geen derde,
  verborgen write** — dus als het commando lokaal over BLE gaat (wat de
  eigen debug-logs claimen), moet het IN deze twee berichten zitten, maar
  dan bit-gepakt in plaats van als losse, byte-uitgelijnde velden (de
  Ghidra-decompilatie laat uitgebreide bit-shift/CONCAT-operaties zien
  vlak vóór de berichten worden opgebouwd). Vervolgplan: bit-niveau in
  plaats van byte-niveau analyse, met nu 5 temperatuur-datapunten
  beschikbaar. Volledige details in het lokale, gitignored
  `docs/crypto-status.md`.
- **GATT-kanaal: sessiesleutel-EXTRACTIEMETHODE bewezen werkend (2026-08-26),
  RE actief in uitvoering sinds 2026-07-03.** Per-sessie key via
  challenge-response, alleen in-memory, niet direct offline af te leiden —
  maar op 26 aug 2026 is een live sleutel daadwerkelijk gevangen (via
  Ghidra-decompilatie + een precies-geplaatste Frida-hook op de
  cipher-aanroep) en cryptografisch gevalideerd: het decrypten van een
  echt waargenomen GATT-schrijfbericht met de gevangen sleutel/IV
  reproduceerde het live gevangen plaintext exact. Dit is **de methode**,
  geen herbruikbare vaste sleutel — de sleutel is per-BLE-sessie. Nog
  open: dezelfde extractie toepassen op het moment van een écht commando
  (nog nooit gezien over BLE — temp-wijzigingen gaan tot nu toe altijd via
  de cloud, zie hieronder), of de sleutelafleiding zelf doorgronden voor
  een volledig-offline aanpak. Volledige technische details (adressen,
  hook-code, validatiebewijs) in het lokale, gitignored
  `docs/crypto-status.md`. Vier fases doorlopen zover:
  - Fase 1 (wire protocol): **klaar** — handshake-framing bevestigd via
    live btsnoop-capture (CCCD-write → 20-byte challenge → 48-byte writes).
  - Fase 3 (offline emulator-replay): **UITGESLOTEN (doodlopend)** — het
    GATT-crypto-pad draait op een Rust async-runtime (tokio); tracen van
    `extProcessBTData` raakt een panic `"tried to use async function in non
    async context"`, en `decrypt_data_with_key` geeft voor elke sleutel
    dezelfde garbage (bereikt de cipher nooit). De Unicorn-emulator kan wel
    synchrone leaf-functies aanroepen (waarom de advert-crypto werkt) maar
    niet de async executor/reactor draaien die de command-crypto nodig heeft.
    De sessie-sleutel is dus NIET offline af te leiden.
  - Fase 2 (live Frida-trace): **actief, nog niet gelukt.** Eerdere aanname
    dat de app nooit via BLE stuurt is **weerlegd**: een live btsnoop/Frida-
    capture ving echte 48-byte GATT-writes tijdens een lopende cook op de
    grill, gecorreleerd met een echte temperatuurwijziging. De app gebruikt
    BLE dus wél, minstens voor bepaalde acties tijdens een actieve cook.
    De sleutel/het commando zelf zijn nog niet ontcijferd — zie
    `docs/crypto-status.md` voor de volledige stand van het live onderzoek.
  - Fase 4 (Ghidra-gestuurde sleutelextractie): **gelukt (26 aug 2026).**
    Headless Ghidra-decompilatie van de cipher-kernfunctie legde de exacte
    aanroepconventie en sleutelbron bloot; een Frida-hook op de precieze
    call-site-instructie ving een live sessiesleutel + IV, cryptografisch
    bevestigd tegen echt waargenomen GATT-verkeer. Zie `docs/crypto-status.md`.
- Native library `libgrillcore_android.so` (Rust ARM64) is alleen nog een
  RE-oracle in lokale (niet-gecommitte) tooling, nooit gedistribueerd.
- **Commando-wireformat: GEKRAAKT (26 aug 2026, nacht, volledig offline).**
  De "bit-gepakt"-aanname hierboven bleek onjuist — het echte probleem was
  een zelf-referentiële XOR-obfuscatiestap in `encrypt_prim`
  (`buf[i] ^= buf[i & 3]` voor elke byte voorbij de eerste 4, zelf-inverse).
  Na het ongedaan maken daarvan is het formaat plat en byte-uitgelijnd:
  17-byte header + 23-byte payload (`bt_data_type`, `mode`, `woodfire`,
  `temp` als platte little-endian u16 Celsius, `seconds` als little-endian
  u32) + 8 random opvulbytes. Veld-voor-veld bevestigd tegen twee
  onafhankelijke echte datapunten (60°C, 90°C) — inclusief een exacte
  match op `seconds: 21600` en `mode: 7`, dus geen toeval. **Live tegen de
  echte grill getest (zelfde nacht, 4 pogingen, inclusief telefoon+Frida):
  zelfs een BYTE-VOOR-BYTE kopie van een zojuist bewezen werkend bericht
  (via de officiële app) werd genegeerd zodra het vanaf de Mac in plaats
  van de telefoon werd verstuurd** — sterke aanwijzing dat het probleem
  niet in de plaintext-velden zit maar op GATT/ATT-niveau (vermoedelijk
  ATT-MTU-verschil tussen macOS/CoreBluetooth en Android/Linux-BlueZ).
  Zie de KERNBEPERKING-sectie hieronder en `docs/crypto-status.md` voor de
  volledige herleiding, het testverslag en `tools/decode_bt_command.py`.

### Aanvulling GATT-kanaal-structuur en live Frida-onderzoek
Vier losse RE-sessies (22 aug 2026: een static-only Ghidra-pass en een
avondsessie met live Frida-instrumentatie op een niet-geroote telefoon;
23 aug 2026: native-niveau Frida-hooking; 26 aug 2026: Ghidra-headless-
decompilatie + sleutelextractie) vonden structurele details van het
GATT-pad en deden grondig live onderzoek naar waar de app de uitgaande
GATT-write triggert. Alle sessies bevestigden ook dat het
async-runtime-probleem hierboven (Fase 3) blijft staan.

**23 aug 2026 (native-niveau):** de interne encrypt/decrypt-kernfuncties
in `libgrillcore_android.so` zijn gevonden (zonder Ghidra-project, via
disassemblage van de JNI-geëxporteerde wrappers) en bevestigd live te
vuren op elke echte handshake — maar het argument dat hoopvol leek voor de
sessiesleutel bleek het MAC-adres te bevatten, niet de sleutel zelf.
Structurele doorbraak: de daadwerkelijke BLE-write loopt via de
open-source library `react-native-ble-manager`, niet via een eigen
Kotlin-wrapper — dat verklaart waarom eerdere Kotlin/Java-niveau hooking
nooit een trigger vond. Een expliciete "temp aangepast"-actie van de
gebruiker correleerde in 4/4 pogingen deze sessie niet met nieuwe
BLE-writes (wel met de al-gedocumenteerde cloud/Ayla-call), wat het
cloud-pad als de daadwerkelijke route voor die actie verder onderbouwt.
De sessie kende ook herhaalde app-crashes (Frida/ART-JIT-instabiliteit op
dit toestel, los van de gehookte functies).

**26 aug 2026 (Ghidra + sleutelextractie):** headless Ghidra-decompilatie
(via het PyGhidra Python-package, niet de GUI) van de cipher-kernfunctie
legde de exacte aanroepconventie en sleutelbron bloot. Een Frida-hook
precies op de aanroep-instructie (niet op de gedeelde functie-entry, die
bleek ook door de TLS/HTTPS-stack van de app gebruikt te worden en
crashte de app bij die aanpak) ving een live sessiesleutel + IV. Deze zijn
cryptografisch gevalideerd: het decrypten van een écht waargenomen
GATT-schrijfbericht met de gevangen sleutel/IV reproduceerde het live
gevangen plaintext exact. Onafhankelijk bevestigd via systeem-Bluetooth-
logs (los van de eigen Frida-hooks) dat routinematige statusweergave via
passief scannen + cloud gaat, geen GATT-connect — GATT-connects gebeuren
alleen bij specifieke, nog niet volledig begrepen gelegenheden. Een
temp-wijziging correleerde ook deze sessie nooit met een BLE-commando
(alleen met de cloud/Ayla-route).

**26 aug 2026 (avond, vervolgsessie: decrypt bevestigd + write-cyclus
gevalideerd):** live sessie tijdens een echte, lopende cook (Dehydrate,
grill zonder internet). Bevestigd dat puur de app openen/naar het
grill-scherm navigeren GEEN GATT-connect triggert (alleen passief scannen)
— pas een daadwerkelijke temperatuurwijziging deed dat. Met alle bekende
hook-adressen tegelijk aangekoppeld (in plaats van een subset) bleken
BEIDE app→device-writes in de connect-cyclus hun eigen encrypt-aanroep te
hebben — de eerdere "tweede write zonder encrypt_prim-call"-mysterie uit
de 23-aug-sessie was dus een dekkingsgat in die sessie's hookset, geen
protocol-eigenaardigheid. Eén app-crash (zelfde bekende Frida/JIT-patroon),
een herhaling zonder crash gaf een volledige, schone cyclus.

Een tweede databpunt (temp-wijziging naar 90°C, na een eerdere naar 45°C)
plus een Ghidra-decompilatie van `encrypt_prim` en zijn drie aanroepers
**herzag de hypothese**: geen van de gedecompileerde functies bevat een
temp/cook-achtige stringreferentie, en een byte-diff tussen de twee
databpunten toont geen isoleerbaar temperatuurveld (wel een sessie-achtige
nonce). De twee gevangen writes zijn dus zeer waarschijnlijk gewoon de
vaste auth-handshake; de echte SetTemp-opdracht moet een derde, nog niet
gevangen write zijn. Verder decompileren vond de generieke
BT-berichtserializer en, één laag hoger, een **message-type-veld
(`iVar6`, ~19 mogelijke waarden) dat in de per-connectie sessiestruct zelf
leeft** (offset `+0x490`) en bepaalt welke velden er in het bericht
terechtkomen — een concreet aanknopingspunt voor een volgende sessie
(traceer wie dit veld SCHRIJFT, of log de waarde live tijdens een cyclus
mét en zonder echte temp-wijziging). Een poging om de bijbehorende
variant-namen uit een naburige stringtabel te lezen leverde geen bruikbaar
resultaat op (waarschijnlijk Rust's `format_args!`-machinerie, geen simpele
naam-tabel). Zie `docs/crypto-status.md` voor de volledige captures, het
AES-verificatiescript, de Ghidra-decompilaties en het herziene vervolgplan.

**Native memory-offsets, Frida-hook-details en de volledige technische
bevindingen staan bewust NIET hier** (zelfde reden als de rest van `tools/`:
niet gepubliceerde RE-details) — zie het lokale, gitignored
`docs/crypto-status.md` voor de volledige stand van zaken, het
validatiebewijs, en het concrete vervolgplan (dezelfde extractie toepassen
op een écht commando, of de sleutelafleiding zelf doorgronden voor een
volledig-offline aanpak).

## ⛔ KERNBEPERKING — commando's sturen (2026-07-03; **HERZIEN 23-12-2026: de 30-08 "ONMOGELIJK"-conclusie is WEERLEGD — offline commando's zijn vrijwel zeker wél mogelijk; zie de HERZIEN-notitie direct hieronder**)

> **HERZIEN 23-12-2026 — offline doorbraak.** De 30-08-conclusie ("write1/
> write2 dragen niet-afleidbare app-interne sessie-staat → offline onmogelijk")
> klopt niet. De missende `counter` in write2 is geen verborgen app-staat maar
> een **challenge-nonce die de grill zélf in zijn broadcast uitzendt**. Die zat
> in een 17-byte header die `extDecryptData` stript (vandaar in álle eerdere
> analyses onzichtbaar); decodeer je de rauwe broadcast met het al bekende
> slot-3-MAC-materiaal + dezelfde XOR-veil als de writes, dan staat de counter
> gewoon in bytes 8-11 van die header. **write2.counter == broadcast.counter**
> is byte-exact bewezen (32-bit match op een echte capture) en verklaart waarom
> álle eerdere live-tests faalden: die echo-den een *stale* counter — niemand
> wist dat de broadcast een header-counter had. Ook de "9-byte-staart" was
> gewoon padding, geen challenge. Sleutelmateriaal is 100% MAC-afgeleid (geen
> pairing-geheim nodig). **Offline algoritme:** connect → notify → lees
> broadcast-counter → write1 (auth, counter=0) → write2 (cook, counter=live).
> **✅ LIVE BEVESTIGD 23-12-2026** vanaf de Mac (`tools/mac_counter_echo_test.py`):
> de grill nam mode/temp/seconds exact over (Dehydrate 50 °C), onafhankelijk
> geverifieerd via `check_state_via_advert.py`. Volledig offline, puur vanaf het
> MAC, zónder pairing/connect-mode. **Daarna ook vanuit HA zelf bevestigd**
> (Target Temperature-number, BlueZ op de HA-host). Volledige herleiding + live-verslag:
> `docs/crypto-status.md`, sectie "23 dec 2026: DOORBRAAK". De bullets hieronder
> in deze sectie zijn historische context — de doodlopende sporen die tot de
> (onjuiste, nu weerlegde) 30-08-conclusie leidden.

- **De grill komt NOOIT op internet — dat is het hele idee.** Dit is een
  harde ontwerp-eis van de gebruiker, niet onderhandelbaar.
- Oorspronkelijk (2026-07-03) live getraced: de officiële app stuurt
  commando's **via de Ayla-cloud** (plaintext property-write
  `SET_Cook_Command`). Bewezen end-to-end met lokale (niet-gecommitte)
  tooling (`201 Created`). Cloud-commando's bereiken een offline grill
  echter nooit (die pollt de cloud niet zonder WiFi) — vandaar de zoektocht
  naar het lokale BLE-commandopad hieronder.
- **Opgelost (26 aug 2026, nacht, volledig offline via Ghidra-decompilatie,
  geen telefoon nodig):** het exacte plaintext-wireformat van het lokale
  BLE-commando is gekraakt en **veld-voor-veld cryptografisch bevestigd**
  tegen twee onafhankelijke echte datapunten (60°C en 90°C). Kern van de
  vondst: de twee al bekende 48-byte writes zijn inderdaad de vaste
  Connect-cyclus (write1=auth, write2=het echte cook-commando), en de
  eerdere "bit-gepakt, geen bytezoektocht vindt iets"-conclusie bleek te
  komen door een **zelf-referentiële XOR-obfuscatiestap** in `encrypt_prim`
  (`buf[i] ^= buf[i & 3]` voor `i>=4`, dus elke byte voorbij de eerste 4
  wordt ge-XOR'd met een cyclisch hergebruikte nonce-byte — vandaar de
  langdurig onverklaarde "herhalende 4-byte tile"). Na het ongedaan maken
  van die stap (zelf-inverse, dus dezelfde functie voor encode/decode)
  ligt een plat, byte-uitgelijnd formaat bloot: 17-byte header (random
  nonce, vaste magic-constante, counter, "ciphermode"-veld, lengte-byte) +
  23-byte payload + 8 random opvulbytes. In de payload: `bt_data_type`
  (byte0, =10), `mode` (byte2), `woodfire` (byte3), **`temp` als platte
  little-endian u16 in Celsius, geen schaling** (byte4-5), `seconds` als
  little-endian u32 (byte6-9) — elk veld matcht exact het al bekende
  `BtGrillCommand`-datamodel uit de logcat-vondst. Volledige herleiding,
  tabel en het herbruikbare `tools/decode_bt_command.py` staan in
  `docs/crypto-status.md`.
- **Live getest tegen de echte grill (26 aug 2026, nacht, 4 pogingen):**
  poging 1-2 (via `bleak` op de Mac, giswerk voor counter/ciphermode)
  faalden. **Poging 3 (telefoon erbij, `frida_gatt_hook.js`) ving een
  ECHTE, bewezen-werkende cyclus** (gebruiker zette 45°C in de officiële
  app) — bevestigde `counter=00000000` voor write1 in een verse sessie
  (klopte dus), en onthulde dat write1/write2 in die cyclus hetzelfde
  `ciphermode`-veld deelden. **Poging 4: write1 BYTE-VOOR-BYTE hergebruikt
  uit die bewezen-werkende cyclus** (dus geen giswerk meer — een letterlijke
  kopie van iets dat zojuist echt werkte), plus write2 met alleen het
  temp-veld gewijzigd, verstuurd vanaf de Mac — **nog steeds genegeerd**
  door de grill (`oven_desired_temp` bleef op de telefoon-waarde staan).
  **Conclusie:** met een bewezen-correcte byte-kopie die alsnog faalt, zit
  het probleem vermoedelijk NIET meer in de plaintext-velden maar
  **buiten de crypto-laag, op GATT/ATT-niveau** — sterkste hypothese:
  macOS/CoreBluetooth onderhandelt een veel grotere ATT-MTU dan Android
  (bevestigd: 64-byte indicaties in één stuk i.p.v. de gedocumenteerde
  20-byte fragmenten) en staat, anders dan Linux/BlueZ, apps niet toe zelf
  een MTU te kiezen — mogelijk reageert de grill-firmware daar anders op.
  Zie `docs/crypto-status.md` voor het volledige testverslag; vervolgstap
  is dezelfde exacte test vanaf een Linux/BlueZ-systeem (bv. de HA-host
  zelf) waar de MTU wel expliciet laag gehouden kan worden.
- **MTU-hypothese VERWORPEN (29 aug 2026, dezelfde test vanaf de HA-host
  zelf via SSH/BlueZ).** Exact dezelfde byte-voor-byte replay (write1 uit
  de bewezen-werkende telefooncyclus, write2 met alleen temp gewijzigd,
  nu naar 75°C) gaf op Linux/BlueZ **dezelfde normale GATT-ACK zonder
  fout, en werd alsnog genegeerd** — `oven_desired_temp` bleef op 40
  staan. MTU-verschil tussen macOS/CoreBluetooth en Android/Linux-BlueZ
  is dus uitgesloten als (enige) verklaring; het bevestigt sterker dat de
  grill zelf `counter`/"ciphermode" tegen een levende sessiestatus
  valideert, ongeacht platform. Setup-notitie: `bleak`/`dbus_fast` hangt
  onherstelbaar op de HA-host (Python 3.14/Alpine-musl-combinatie) —
  gebruik `py3-dbus`/`py3-gobject3` (klassieke synchrone dbus-python-
  bindingen) voor GATT-werk daar, met `bluetoothctl` voor de
  connect/disconnect-stap zelf. Volledig testverslag en de bruikbare
  scripts in `docs/crypto-status.md`.
- **Counter/ciphermode DEFINITIEF VRIJGEPLEIT als blokkerende factor (29
  aug 2026, drie live telefoon+Frida-cycli).** `write1.counter` bleek een
  simpele in-memory keten (= vorige cyclus se `write2.counter`) die bij
  elke app-herstart terugvalt naar 0 — en een derde live cyclus bewees dat
  de ECHTE app zelf zowel counter=0 (na herstart) als een niet-nul
  keten-waarde (zonder herstart) gebruikt, en de grill **accepteert
  allebei zonder onderscheid**. Counter/ciphermode zijn dus hoogstwaar-
  schijnlijk gewoon lokale boekhouding, niet iets dat de grill valideert
  — dit spoor is uitgeput, ook na een from-scratch-poging met de
  exact-juiste live keten-waarde (die ook al genegeerd werd, zie
  hierboven). Een bredere Frida-hook op `cipher_setup`'s eigen entry
  point (niet alleen de twee bekende encrypt_prim-call-sites) bevestigde
  bovendien dat de mystery-`decrypt_prim`-aanroep vlak vóór write2 dat
  AES-aanroeppunt NOOIT gebruikt — `cipher_setup` blijkt **encrypt-only**;
  decrypt_prim's eigen AES-decrypt-primitive zit op een nog onbekend
  adres (verwacht bij een fixslice/bitsliced AES-implementatie, die
  doorgaans aparte encrypt/decrypt-rondefuncties heeft). Sterkste
  overgebleven hypothese: de blokkade zit **buiten** de 48-byte
  plaintext-velden, mogelijk op BLE-link-layer/pairing-niveau (bonding
  alleen blijkt niet genoeg) of in een nog niet uitgelezen GATT-attribuut
  (bv. de nooit onderzochte `b001`-read-characteristic). Volledig
  testverslag, de drie-cycli-tabel en het concrete vervolgplan in
  `docs/crypto-status.md`.
- **decrypt_prim's rauwe AES-primitive gevonden en live geverifieerd (29
  aug 2026, zelfde avond, Ghidra + Frida), maar blijkt niet universeel
  gebruikt.** `FUN_002149d8` (real 0x1149d8) is een pure, ongeobfusceerde
  AES-256-ECB-blokdecrypt — cryptografisch bevestigd tegen 8 live blokken
  over twee sessies (exacte match met pure Python `AES.decrypt`). Bijvangst:
  de statische advertisement-decode bleek een aparte, simpelere wrapper
  (niet via decrypt_prim) die live 1-op-1 bevestigd is tegen `crypto.py`
  (het MAC-adres verscheen letterlijk in een gedecodeerd blok). **Maar**:
  de korte 64-byte identiteits-broadcast-decrypt — en daarmee ook de
  mystery-decrypt vóór write2 waar dit spoor ooit mee begon — gebruikt
  GEEN van beide gevonden primitives; dat mechanisme is nog onbekend (3e,
  nog niet gelokaliseerd codepad). Aangezien counter/ciphermode al eerder
  deze sessie losstaand zijn uitgesloten als blokkerende factor, heeft dit
  spoor geen directe prioriteit meer voor het commando-vraagstuk zelf —
  wel voor het volledig decoderen van `b001`/GATT-state. Volledige
  technische details in `docs/crypto-status.md`.
- **Timing-hypothese getest en VERWORPEN (29 aug 2026, nacht).** Alle
  eerdere pogingen gebruikten multi-seconden-pauzes tussen write1/write2;
  live telefoon-captures lieten een echte gap van slechts ~200ms-1s zien.
  Een volledig vers bericht (nieuwe random velden, temp=55) met de
  write1→write2-gap teruggebracht naar 200ms kreeg nette GATT-ACKs maar
  werd **ook genegeerd** (`oven_desired_temp` bleef op 50 staan). Timing
  binnen een venster van enkele seconden is dus ook uitgesloten.
- **9-byte-staart / challenge-hypothese ONTKRACHT (29 aug 2026, nacht, offline
  Ghidra + grondwaarheid).** De laatste applicatielaag-hypothese — dat de
  ~9-byte staart van de identiteits-broadcast een challenge is waar write1 op
  moet antwoorden — is verworpen: de bewezen-werkende write1-plaintext is
  volledig verklaard (random nonce + magic + counter=0 + per-cyclus ciphermode
  + `bt_data_type=16` + **nul-payload** + random padding), de staart komt er
  nergens in voor, en write1's AES-sleutel/IV zijn MAC- (niet challenge-)
  afgeleid. Ghidra-bijvangst: de parser die als "challenge-parser" gold
  (`FUN_0022f11c`) is in werkelijkheid de **advertisement-decoder** (dispatcher
  `FUN_003aa168` ← JNI `extProcessBTData` = scan-result-handler); de 64-byte
  GATT-broadcast gaat via `extDecryptData` naar de JS-laag en wordt door geen
  enkele native functie in het send-pad geconsumeerd. Reproduceerbaar:
  `tools/analyze_challenge_tail.py`; details `tools/dispatcher_output.txt` +
  `docs/crypto-status.md`.
- Stand van zaken: **read-only monitoring = opgelost/lokaal/shipped.**
  **Commando's sturen: het cryptografische wireformat is volledig gekraakt
  en veld-voor-veld bevestigd** (sleutelmateriaal, wire-envelope, het
  exacte commandoformaat inclusief temp-veld). **Grondig uitgesloten als
  blokkerende factor: MTU, counter/ciphermode, timing, de 9-byte-staart/
  challenge, ÉN het GATT write-type** — de hele 48-byte plaintext-laag, de
  encryptie, de verzendtiming, de "challenge" en het write-type zijn nu
  getest en verworpen. **Write-type offline beslist (30 aug 2026):** de
  Hermes-JS-bundle gedecompileerd (`hermes-dec`) toont dat de app-commando-
  verzender `sendBTCommand` `SNBleManager.write(..., withoutResponse=false)`
  aanroept — dus **mét response**, exact zoals al onze `response=True`-tests.
  Diezelfde decompilatie bevestigt: geen `createBond`/pairing en geen
  verborgen "registreer central"-stap in de connect-flow (`connect`→
  `retrieveServices`→`requestMTU`→notify→`write`). **Daarmee zijn de hele
  applicatielaag én de JS-BLE-laag uitgeput.**
- **DEFINITIEVE CONCLUSIE (30 aug 2026, live Frida-17 dual-capture — zie
  `docs/crypto-status.md`):** een werkende dual-capture (native rauwe-JNI +
  Java via `frida-compile`/`frida-java-bridge`) ving complete commando-cycli
  byte-voor-byte (write1/write2 + broadcasts + fysieke GATT-writes). Ontleding
  van meerdere cycli: **write1 (auth) is challenge-onafhankelijk; de counter en
  "ciphermode" zijn app-interne sessie-staat** — het ciphermode-veld bevat een
  **per-app-run sessie-ID** (bytes 14-15, constant binnen een app-run, anders
  na elke app-herstart) plus per-bericht counters. **Deze staat komt NIET uit
  de broadcast, de MAC of de KDF** (meermaals getest, geen match), en onze
  eigen/hergebruikte waarden werden live geweigerd. **Dus: de grill valideert
  sessie-staat die alleen de app (of een live Frida-hook) kent — volledig-
  offline commando's precomputen is vrijwel zeker onmogelijk.** Sterk vermoeden
  (gebruiker + data): die sessie-staat/het valideringsgeheim is vastgelegd bij
  de initiële pairing/WiFi-onboarding, wat het zonder dat geheim onhaalbaar
  maakt. **Enige controle-route: een Frida-bridge** (telefoon met de app +
  Frida bij de grill, die HA→grill brugt door de gewenste temp in de app's
  eigen geldige commando te injecteren). Cloud-control
  blijft optioneel voor wie de grill wél op WiFi zet.
  **[ACHTERHAALD 2026-12-23 — zie KERNBEPERKING-HERZIEN bovenaan:** de
  sessie-staat bleek de door de grill uitgezonden broadcast-counter, offline
  decodeerbaar; `gatt_crypto.py` is alsnog geland en `control.py` heeft het
  echte offline write-pad achter een guard. Live bevestigd (Mac + HA), dus
  geen Frida-bridge nodig.]

## Huidige prioriteit
De integratie is herschreven naar **passief BLE advertisement scannen**
(geen GATT-verbinding, read-only sensors/binary_sensors). De crypto is
opgelost en meegeleverd als pure Python. Openstaand:
1. ~~De extractie van de twee manufacturer-data AD-structs...~~ **OPGELOST,
   bevestigd live op 2026-07-03:** `service_info.raw` bevat beide AD-structs
   (company id 0x0C4F, 20 en 23 bytes) zodra de adapter actief scant; de
   `manufacturer_data`-dict houdt door een company-ID-collision maar EEN van
   de twee payloads over, dus het `raw`-pad is verplicht (niet
   optioneel/fallback-only).
   - **Actief scannen is vereist**: de 23-byte helft reist mee in de BLE
     scan response, die alleen naar actieve scanners wordt verstuurd. Bij
     passief scannen komen alleen 20-byte helften binnen en kan de state
     nooit gedecodeerd worden. De coordinator detecteert dit (30
     opeenvolgende ongepaarde 20-byte helften) en maakt een Repair issue
     aan (`passive_scanning_<entry_id>`) die de gebruiker naar
     Instellingen → Reparaties verwijst.
2. Advertisement-veldsemantiek verder bevestigen tegen live cook-sessies
   (zie `docs/crypto-status.md`).

## Leespad bevestigd via macOS interne Bluetooth-adapter (22 aug 2026)
Los van HA: standalone script (`tools/scan_read_test.py`, niet gecommit)
gebruikt `bleak` op de interne Bluetooth-adapter van een Mac (macOS 26.6.2)
om te scannen, en importeert de integratie's eigen `crypto.py`/
`advert_decode.py`/`advert.py` rechtstreeks (die zijn HA-onafhankelijk).
Bevestigd tegen een levende cook-sessie (Dehydrate, oven 93°C/doel 40°C,
aftellende timer) — decode klopt end-to-end, los van HA.

Twee macOS/CoreBluetooth-eigenaardigheden die het kostte om dit werkend te
krijgen (niet HA/Linux-specifiek, dus relevant voor toekomstig macOS-dev-werk):
- **Bluetooth-toegang is een aparte macOS-permissie per app**, los van de
  systeem-Bluetooth-toggle. `bleak` faalde eerst met de misleidende
  foutmelding `"Bluetooth device is turned off"` terwijl BT gewoon aanstond
  — dat is CoreBluetooth's generieke fout voor ontbrekende TCC-permissie.
  Opgelost via Systeeminstellingen → Privacy & Beveiliging → Bluetooth →
  (de app die het proces start, bv. VS Code) aanzetten.
- **macOS/CoreBluetooth geeft nooit het echte BLE MAC-adres aan apps**
  (privacy-feature) — `device.address` is een per-app gegenereerde UUID, dus
  filteren op het MAC-adres van de grill (zie `ENVIRONMENT.md`) werkt hier
  nooit. Matchen moet op `local_name` (`NCEU*`) of manufacturer-data
  company id (0x0C4F/3151).
- **Geen company-ID-collision op dit macOS-CoreBluetooth-scanpad**: de
  `manufacturer_data`-dict gaf hier gewoon alle 43 bytes (beide AD-structs)
  in één entry, zonder dat het `raw`-AD-struct-pad nodig was. Staat haaks op
  de HA/BlueZ-situatie hierboven (sectie "Huidige prioriteit", punt 1) waar
  het `raw`-pad wél verplicht is — die collision is dus specifiek een
  BlueZ/Linux-ding, geen universeel CoreBluetooth-probleem.

## GrillState structuur (bevestigd via Android logcat)
```python
state: "Idle" | "Preheating" | "Cooking" | "CookComplete" | "Error" | "powered OFF"
lidOpen: bool
woodFire: bool
cookType: "NotSet" | "Timed" | "Probe"
cookMode: "NotSet" | "Grill" | "AirCrisp" | "Roast" | "Bake" | "Broil" | "Smoke" | "Dehydrate" | "MaxRoast" | "SlowCook"
oven.on / oven.desiredTemp / oven.currentTemp / oven.timeSet / oven.timeLeft
probe1/probe2: active / pluggedIn / desiredTemp / currentTemp / state / cookProgress
ignitionProgress / preheatProgress / cookProgress / restingProgress (0-100)
connectedToBluetooth / connectedToInternet / error
```

## Architectuur (herschreven, commit eb7fff5)
- **Passief advertisement scannen** — géén GATT-connect. Pipeline:
  `bluetooth.py` (passieve callback) → `crypto.py` (decrypt) →
  `advert_decode.py` (bit-fields) → `advert.py` (state-mapping) →
  `coordinator.py` (presence via advert-recency) → read-only entities.
- **Bediening (sinds 23-12-2026, altijd aan, geen guard meer):** `control.py`
  (`NinjaWoodfireControl`, gedeeld via `coordinator.control`) stuurt één en
  hetzelfde cook-commando (mode/temp/seconds/woodfire) via een korte GATT-cyclus
  (counter-echo, `gatt_crypto.py`). Twee regimes:
  - **Grill cookt** (advert mode ≠ 0): mode/temp/tijd/woodfire wijzigen wordt
    direct verstuurd; de overige waarden komen uit de live state.
  - **Grill idle**: wijzigingen gaan alleen naar een in-memory **cook plan**;
    pas "Start Cook" (button) of de actie `ninja_woodfire.start_cook` verstuurt.
  - **Stop** = het app-stopcommando: mode 1, temp 0, seconds 0 (uit
    `extStopCook`). Let op: mode 1 is óók Grill — stop wordt expliciet
    onderscheiden (`stop=True`), niet aan de mode herkend.
  - Woodfire komt tijdens een cook uit de broadcast (h11). "Done" telt als
    idle (nieuwe cook kan klaargezet en gestart worden). Een modewissel zet
    temp/tijd binnen de grenzen van de nieuwe mode.
- Entiteiten: `select.py` (Cook Mode, Grill Level LO/MED/HI, Probe 1/2 Preset:
  Off/Manual/voedsel+gaarheid), `number.py` (Cook Temperature — niet in
  Grill-mode — en Cook Time, met min/max/stap per mode uit `const.MODE_LIMITS`;
  Probe 1/2 Target 40–99 °C), `switch.py` (Woodfire + Connect-scantoggle),
  `button.py` (Start/Stop Cook, Power On), sensors (State incl. "Turn food", Preheat
  Progress, Grill Temperature, Time Remaining, Probe 1/2 Temperature),
  binary_sensors (Connected, Lid, probe plugged). Probe-controls zijn alleen
  beschikbaar als de probe is aangesloten. Verwijderde entiteiten worden bij setup uit
  het entity registry gehaald (`_REMOVED_ENTITY_KEYS` in `__init__.py`).
- **Instelscherm** (`config_flow.py`): de lijst toont alleen apparaten met naam
  `NCEU*` of company id 0x0C4F die nog niet zijn toegevoegd (bekend van één
  grill, dus geen garantie voor andere modellen). Elk ander adres kan getypt
  worden; bij geen signaal of niet herkend eerst een waarschuwing met vinkje
  `add_anyway`, dat alleen telt voor dat adres. Optie `dashboard`: link
  "Bezoeken" op de apparaatpagina (`configuration_url`), leeg = geen link; te kiezen
  uit een lijst (`dashboards.py`, leest HA's `lovelace`-data), kaartpagina's bovenaan.
  Teksten in `strings.json`, `en.json` en `nl.json` gelijk houden (getest).
- **Diagnosebestand:** nooit het MAC-adres, ook niet in een issue-id (HA zet die
  er zelf bij). `oven_current_temp_f` is °F, zoals de grill het uitzendt.
- **Modes van de Woodfire Pro Connect XL** (commando én advert header[3]),
  allemaal live bevestigd (24-12-2026), met de grenzen van het paneel
  (`const.MODE_LIMITS`):
  1 Grill LO 204 / MED 235 / HI 265 °C, 1 min–1 u; 2 Smoke CLD 55, dan
  60–210 stap 5, 10 min–12 u, woodfire altijd aan; 4 Bake 120–210 stap 10,
  1 min–4 u; 5 Roast 120–220 stap 5, 1 min–4 u; 7 Dehydrate 40–90 stap 5,
  10 min–12 u; 8 Reheat 130–210 stap 5, 1 min–1 u. Woodfire kan bij alle
  andere modes aan. 3 Air Crisp en 6 Broil staan in de app-tabel maar zitten
  niet op dit model (niet aangeboden).
- **Header-velden live ontcijferd** (23/24-12-2026):
  - h4 = fase: 2 ontsteken ("ING", woodfire), 3 preheaten, 4 op temp/koken,
    5 koken bij een probe-cook (live 24-12-2026), 8 deksel open tijdens cook, 0 geen cook of klaar. Na stop: kort mode≠0
    met fase 0, daarna mode 0.
  - h17 = displaymelding: 1 "add food", 4 "flip" (~10 s, precies halverwege
    de timer; live bevestigd 24-12-2026, Grill LO 4 min), 6 "done", 7 "get
    food", 15 "add food" bij een probe-cook (probe al op doel), 2 "lid or grill" (start
    geweigerd: deksel open of grillplaat eruit; h2 = 10; de grill onthoudt de
    cook en start zodra het deksel dicht gaat; live 24-12-2026), 13 "done" na
    de rust van een probe-cook (blijft staan tot stop, deksel open doet niets),
    8 één keer gezien (~2 s voor idle na een gestopte probe-cook, mogelijk "End"), 3 ongeveer "close lid" (deksel open tijdens ontsteken; live
    26-12-2026 → State "Close lid"); 5 nog niet gezien. Niet af te leiden uit de JS-bundle (die kent alleen fasenamen: infusion, ignition, preheat, add food, cooking, resting). Deksel open bij "get food" →
    idle.
  - h5 = voortgang ontsteken/preheaten: de 8 puntjes op het display (12,5 %
    per stap, ~50 s per puntje bij ontsteken). Kan stappen overslaan als de
    grill al heet is; bevriest daarna (dus alleen tonen in fase 2/3).
  - h9 = hoogste bit van de doeltemperatuur (h19 is 8 bits): HI = 256+9.
  - h2 = aan/uit (live 24-12-2026): 3 uit (standby), 9 "bye" (~3 s bij
    uitzetten), 4 aan/idle; 5, 6, 7 gezien terwijl aan (7 vooral tijdens
    koken). 3 en 9 → State "Off" (`advert.POWER_OFF`).
  - h10 = deksel open (ook als idle) — óf grillplaat eruit (live 24-12-2026: ook 1 met deksel dicht zonder plaat). h11 = woodfire. h12 = onbekend (NIET "preheat overgeslagen": bleef 0 bij een live skip, 24-12-2026). h7 = 1 bij een probe-cook.
  - h13 tijd over, h18 ingestelde tijd (s). **Bij een probe-cook (h7 = 1) niet:**
    h18 is dan voortgang in % (t.o.v. het doel bij de START van de cook, ook als
    het doel later wijzigt) en h13 is betekenisloos; Cook Time en Time Remaining
    zijn dan unknown (live 26-12-2026). h14 "grilltemp" in °F volgt de
    temperatuur bij Grill, maar blijft bij Roast ver onder het doel (bij
    "add food" op 220 °C slechts 139 °F) — wat dit veld meet is nog onduidelijk.
  - h15 / h16 = temperatuur probe 1 / probe 2 in °C.
  - Probe-blok: veld 1 aangesloten, 2 doel ingesteld, 3 = voorkeuze
    (vlees+gaarheid; veld 7 is dan GEEN doeltemp, bv. 75 bij rare beef = 42 °C
    op display), 5 = voedsel (1 Beef, 2 Chicken, 3 Pork, 4 Fish, 5 Lamb),
    6 = gaarheid (positie in de lijst van dat voedsel, vanaf 0; bv. Beef
    Medium 5 = 4), 7 = handmatige doeltemp °C, 4 = probe-status (live
    24-12-2026: 1/3/4 opwarmen/op doel, 5 rust ("rest", 5 min), 6 klaar),
    8 = rustseconden (telt op tijdens status 5). Status 5 → State "Resting". Temperaturen per voorkeuze uit
    de app-tabel (EU) in `const.PROBE_PRESETS`, live bevestigd 24-12-2026.
    Een voorkeuze kan alleen bij het starten gekozen worden, niet tijdens een cook.
  - **Probe in het commando** (live bevestigd 24-12-2026, Mac): payload-bytes
    10-15 = probe 1, 16-21 = probe 2 (live bevestigd 24-12-2026 vanuit HA), byte 22 =
    skip_preheat (live bevestigd 24-12-2026: tijdens preheat de lopende cook
    opnieuw sturen met byte 22 = 1 → direct "add food"; in het startcommando
    genegeerd; zonder het byte blijft hij preheaten; knop Skip Preheat). Per probe: doeltemp u16 LE °C, soort (0 handmatig, 1
    voorkeuze), voedsel, gaarheid, ingesteld (1). Alles 0 = geen probe-doel.
    Via BLE kan het probe-doel óók tijdens een cook gewijzigd worden (paneel
    niet). Elke herzending tijdens een cook moet de live probe-doelen
    meesturen, anders wist je ze (`control._live_probes`). Voedsel 0 bij
    voorkeuze = doel 0 → grill meldt meteen "done".
  - Keuzes op het paneel zonder start worden niet uitgezonden. Wijzigingen
    tijdens een cook op het paneel moeten bevestigd worden (piep).
  - Het commando-veld seconds = nieuwe timer (bij aanpassen de resterende tijd
    sturen). Woodfire is niet tijdens een cook te wijzigen (grill geeft
    foutpiep). Wel op het paneel: één druk op de woodfire-knop ontsteekt opnieuw
    na bijvullen (h4 4→2, h5 vanaf 0, cook loopt door, ~5 min; live 26-12-2026).
    Via BLE nog niet getest (zie ROADMAP). Geen enkel veld verraadt of er nog
    pellets of rook zijn; h11 blijft 1. **Herzien 24-12-2026:** een uitgeschakelde grill met stekker erin
    blijft uitzenden én neemt commando's aan; het stopcommando zet hem aan
    (display aan, idle, geen cook) = knop Power On. Uitzetten via BLE kan
    niet (geen commando in de app; stop op een idle grill doet niets).
- **Dashboardkaart** (`frontend.py` + `frontend/ninja-woodfire-card.js`):
  eigen kaart, licht/donker volgens het HA-thema.
  Vindt entiteiten via websocket `ninja_woodfire/grills` op de vaste key in de
  unique_id (nooit op entity-ID-prefix). Gebruikt alleen standaard services.
  Tekent niet opnieuw terwijl een invoerveld/lijst focus heeft. Teksten in de
  kaart: Engels. Wijzigingen tijdens een cook zijn direct zichtbaar en gaan 1 s
  na de laatste druk als één commando weg. Optie `hide_probe_presets`:
  alleen Off/Manual in de probe-lijst. Optie `sensors`/`sensors_show`: extra
  sensors (alleen lezen) met tijdelijke naam/doel of tijdelijk verborgen, 24 u bewaard in HA's
  frontend-opslag per gebruiker.
- **Meldingen-blueprint** (`blueprints/automation/ninja_woodfire/`): online, add
  food, turn food, food ready; naar één of meer telefoons, met de naam van de
  grill (`{{ grill_name }}`).
- `commands.py`, `grillcore_native.py`, de map `lib/`: blijven verwijderd
  (waren voor een oude GATT-connect-aanpak). Niet opnieuw aanmaken.

## Commit stijl
```
feat(bluetooth): add retry logic
fix(protocol): handle empty payload
test(coordinator): cover reconnect flow
docs: update gatt spec
```

## Testcommando's
```bash
pytest tests/ -v            # met --cov: minimaal 95% (ook in CI)
node --test tests/card.test.js
```

## Belangrijke bevindingen
- `libgrillcore_android.so` vereist `liblog.so` (Android-specifiek) — niet beschikbaar op HA OS
- Per-sessie encryptie: twee captures van identieke grill-state verschillen 48/48 bytes
- 48-byte writes = waarschijnlijk 3× AES-16-byte blokken of 16-byte nonce + 32-byte ciphertext
- coxtor/ninja-woodfire-integration is al bekeken als referentie (cloud-aanpak, niet ons doel)
- GitHub Actions workflows aanwezig: release.yml (tag-triggered) en validate.yml

## Nooit committen
- Device MAC adressen of DSN nummers
- Ninja account credentials
- Raw BLE captures (staan in .gitignore onder captures/)
- libgrillcore_android.so (proprietary)