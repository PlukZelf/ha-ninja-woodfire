# HA Ninja Woodfire — Claude Code Context

## Project doel
Lokale Home Assistant integratie voor de Ninja Woodfire Pro outdoor grill via BLE.
Geen cloud, geen Ninja account. GitHub: https://github.com/PlukZelf/ha-ninja-woodfire

## Omgeving
- HA Core 2026.6.4 / OS 18.0 / Supervisor 2026.06.2
- HA host: 192.168.10.100 (ARM64, aarch64-linux-musl)
- Apparaat MAC: (geredigeerd — zie lokale, gitignored `ENVIRONMENT.md`) | BLE naam: NCEU0ce5a3198052
- Android testtelefoon: Pixel 7a (42161JEHN02729), USB debugging aan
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
- **GATT-kanaal, sleutelmaterialen beide richtingen offline afgeleid
  (2026-08-26, late sessie).** App→device gebruikt `kdf(mac_raw)[4]` en
  device→app gebruikt `kdf(mac_raw)[3]`; beide key/IV-paren zijn live
  byte-voor-byte tegen de native cipher-aanroepen bevestigd. Een
  temperatuurwijziging in de officiële app bereikte een offline grill via
  lokaal BLE nadat de app eerst online was opgestart. Nog open: de native
  device→app-decrypt-primitive is niet byte-identiek naar Python geport en
  het plaintext-wireformat van uitgaande BLE-commando's is onbekend. De
  volledige lokale RE-notities blijven gitignored.
- **GATT-kanaal, ENCRYPT-richting (app→device): volledig offline afgeleid
  (2026-08-26, avond).** De sleutel/IV die de app gebruikt om schrijven
  naar de grill te versleutelen is GEEN per-sessie-toeval — het is een
  deterministische functie van het device-MAC-adres, bevestigd met twee
  onafhankelijke live captures (zelfde berekening, twee losse sessies,
  byte-voor-byte identieke sleutel/IV). Volledig offline te berekenen in
  Python, geen telefoon/Frida meer nodig voor deze richting. Dit lost de
  ENCRYPT-kant van de KERNBEPERKING hieronder principieel op. Nog open:
  de DECRYPT-richting (device→app) gebruikt een aparte sleutel, afleiding
  nog niet gevonden, en het daadwerkelijke commando-plaintext-wireformat
  is nog niet gereverse-engineerd. Volledige technische details in het
  lokale, gitignored `docs/crypto-status.md`.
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

**Native memory-offsets, Frida-hook-details en de volledige technische
bevindingen staan bewust NIET hier** (zelfde reden als de rest van `tools/`:
niet gepubliceerde RE-details) — zie het lokale, gitignored
`docs/crypto-status.md` voor de volledige stand van zaken, het
validatiebewijs, en het concrete vervolgplan (dezelfde extractie toepassen
op een écht commando, of de sleutelafleiding zelf doorgronden voor een
volledig-offline aanpak).

## ⛔ KERNBEPERKING — commando's sturen (2026-07-03)
- **De grill komt NOOIT op internet — dat is het hele idee.** Dit is een
  harde ontwerp-eis van de gebruiker, niet onderhandelbaar.
- Live getraced: de officiële app stuurt commando's **via de Ayla-cloud**
  (plaintext property-write `SET_Cook_Command`), NIET via BLE. Bewezen
  end-to-end met lokale (niet-gecommitte) tooling (`201 Created`).
- **MAAR:** cloud-commando's bereiken de grill alleen als de grill zélf de
  cloud pollt over WiFi. Een offline grill pollt nooit → commando blijft
  eeuwig in de cloud staan. HA-internet helpt niet; de kapotte schakel is
  cloud→grill, die het internet van de *grill* vereist.
- **Gevolg:** het enige kanaal dat een offline grill bereikt is lokaal BLE
  = het GATT-write-pad. De MAC-afgeleide keymaterialen zijn nu bekend, maar
  lokaal commando's sturen blijft geblokkeerd op het onbekende plaintext-
  wireformat en de nog niet volledig geporteerde device→app-decryptie.
- Stand van zaken: **read-only monitoring = opgelost/lokaal/shipped.**
  Commando's sturen = geen werkende route voor een air-gapped grill.
  Cloud-control blijft als optionele feature voor gebruikers die hun grill
  wél op WiFi zetten.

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
     aan (`passive_scanning_<address>`) die de gebruiker naar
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
  filteren op het MAC-adres uit dit document (`0C:E5:A3:19:80:52`) werkt hier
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
- Sensors + binary_sensors = read-only (advert). **Update 2026-07-07:** op
  verzoek van de gebruiker is de control-laag alvast vooruitgebouwd zodat hij
  klaarstaat zodra de GATT-write-crypto valt:
  - `number.py` (Target Temperature) + `control.py` (NinjaWoodfireControl).
  - `control.py` raist `ControlNotReady` tot de crypto er is; setten faalt dus
    nu netjes met een duidelijke HA-melding (geen crash, geen valse belofte).
  - Zodra `gatt_crypto` (pure Python) landt, hoeft alleen `control.py` het echte
    connect→handshake→encrypt→write-pad te krijgen.
  - **Update 2026-08-22:** `switch.py` (`switch.ninja_woodfire_connect`) is
    inmiddels wél toegevoegd, door een andere bijdrage — een aan/uit-toggle
    voor connectie-tracking (scan aan/uit), geen GATT-write-commando. Staat
    los van de hierboven genoemde control-laag/crypto-afhankelijkheid.
- Nog NIET aangemaakt (pas zinvol ná de GATT-write-crypto): `select.py`
  (cook mode), `button.py` (power/start-stop), `time.py` (timer).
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
pytest tests/ -v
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