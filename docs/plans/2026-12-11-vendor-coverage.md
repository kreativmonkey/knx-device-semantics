# KNX manufacturer coverage for private homes

Research snapshot for 11 December 2026. Start with **Gira, JUNG, ABB / Busch-Jaeger
and Theben**, subject to clearing the source terms below. Pilot a wall control,
a switch or blind actuator, and a heating or presence device before expanding
each family. Gira is the first choice because it combines the strongest adoption
evidence after MDT with an existing [DALI mapping] and public per-product files.
Theben gives the first batch a full-database candidate and adds heating, shading,
and sensing. Hager / Berker ranks high on demand and has an explicit license
restriction on the proposed workflow.

## Evidence and counting

- The [1Home project study] analyzed more than 10,000 anonymized ETS files from
  1Home Bridge users worldwide. The percentages below are its published
  manufacturer figures. The sample skews toward installations using 1Home and
  includes installed generations. There is no DACH residential market-share
  denominator. The separate [1Home wall-control survey] reports Gira at 20% and
  JUNG at 10% among its respondents, which gives JUNG a higher residential
  priority than the global brand figures alone suggest.
- Read the [KnowNX residential selection guide], the [KNX Germany member list],
  KNX Association's [Munich home case study], the [Swiss KNX directory], and
  selected discussions on KNX-User-Forum, Home Assistant, and OpenKNX-related
  topics. The [KNX-User-Forum presence discussion] compares Steinel and B.E.G.
  The [OpenKNX presence documentation] links its release thread, and the
  [Austrian presence thread] compares the OpenKNX device with Steinel. Search
  indexing on the forums was uneven. These threads support product-family
  selection. The ordering among specialists has low confidence.
- **Index** counts distinct application numbers in the owner's 25 November
  2026 alternative-catalog snapshot, taking the greatest hexadecimal version
  per manufacturer ID and application number. **KNXprod** counts those numbers
  for which at least one entry at that latest version is explicitly indexed as
  `.knxprod`. A number can have multiple builds or serve different products in
  different versions. Keep co-branded manufacturer IDs distinct. The count is
  a starting inventory, with legacy and commercial entries present.
- **Current check** counts latest-index numbers with an order-number or product
  family match in the cited current listing or sampled product pages. PDF
  matches are candidates after normalizing SKU spacing and punctuation. A
  product match alone cannot establish that its indexed version is the one
  offered today. A partial list, unmatched SKU, or omitted application number
  leaves current status open. The table flags archive and discontinued examples
  where identified. The complete current application counts remain unknown
  because the public product lists do not cross-reference every SKU to an ETS
  application number and build. Product data introduced after the snapshot can
  also be missing.
- **Blocked** means a required sign-in or a public clause that conflicts with
  the planned acquisition or publication. **Unclear** means the available terms
  leave that route or the reuse of the proposed fields unresolved. **OK** would
  require a clear basis for both acquisition and the proposed publication.
  No route reviewed here reached that threshold. Where no ETS-specific use
  clause was public, the table quotes the best available notice or the vendor's
  statement of the source's intended use. The access findings describe public
  pages and their links. No ETS payload was requested, so a last-step prompt
  or a package-specific license could still surface.

## Priorities

| Rank and manufacturer | Residential evidence and relevant lines | Index / KNXprod and current check | Official ETS source and access | Terms and recommended batch |
| --- | --- | --- | --- | --- |
| **1. Gira** · `0008` | 17.8% in the 1Home project study. G1 is installed on every floor in the Munich case. Tastsensor 3 is common in existing homes. Start with **System 55 Tastsensor 4**, switching/blind and heating actuators, Mini presence, DALI Gateway Colour, G1 and X1. [Current KNX range] · [Munich case] · [HA Gira thread] | **450 / 388**. 76 numbers matched against the Swiss assortment. The per-product download list also carries Tastsensor 2 and InfoTerminal Touch as legacy ETS2/3 entries. [Assortment] · [Product files] | [Gira ETS download hub] links a complete **ETS4** database and public individual archives, including modern ETS5/6 applications. A current complete ETS5/6 mirror was not identified. | **Unclear.** “Alle Rechte vorbehalten.” The AppShop terms address a separate account-based channel. The public per-product ETS route has no explicit grant for the extracted fields. **A.** [Gira imprint] · [AppShop terms] |
| **2. JUNG** · `0004` | 8.7% in the project study and 10% in the wall-control survey. Start with **F 40 and F 50** rockers and controllers in A, AS, CD and LS, **F 10**, **LS TOUCH**, switching/blind actuators, heating and Mini presence. [JUNG KNX catalogue] · [Wall-control survey] | **468 / 393**. Current range confirms F 10, F 40, F 50 and LS TOUCH. One F 50 compact room-controller number matched by model family. Full subtotal unverified. The catalogue exposes a separate discontinued-products section. [Current manual sensors] · [F 50 compact room controller] · [Discontinued products] | Public [KNX 2900 page] exposes full ETS5 and older mixed-version databases. Individual files live on the product download pages. | **Unclear.** “Datenbank ETS5” labels the public file. The imprint and sales terms give no ETS extraction or publication grant for this route. **A.** [KNX 2900 page] · [JUNG imprint] · [JUNG sales terms] |
| **3. ABB / Busch-Jaeger** · `0002` / `0007` | 7.4% ABB and 4.9% Busch-Jaeger in the project study. **SA/S Combi and Standard**, **JRA/S** blinds and **VAA/S** heating have residential uses. For walls and panels, prioritize **Busch-Tenton**, **SmartTouch** and **IQTouch**. [ABB i-bus range] · [Busch residential panel launch] · [HA Powernet thread] | ABB **554 / 509**, Busch-Jaeger **417 / 351**. Current ABB energy-switch SKU `2CDG110272R0011` matches one application. The SmartTouch 7/10 family shares application number `6136` across brands and generations, so the latest row alone cannot inventory both. Busch `6136/100 C-102` is listed in its archive. [ABB 2026 price list] · [Busch SmartTouch 7] · [Busch archive example] | [Busch software] links the complete **ETS5 Applications Busch-Installationsbus KNX** package via ABB and has archived full databases. [ABB support] points to the ABB and Busch per-product catalogues. No separate current complete ABB i-bus package verified. Public pages, with some device-specific DCA or plug-in requirements. | **Unclear.** ABB's general site terms prohibit automation that “sends more requests to our servers than a human can reasonably produce.” The clause is rate-based and expressly scoped to `www.abb.com`. Confirm terms for ABB Library, the Busch archive and the underlying ETS payload. **A.** [ABB site terms] · [Busch imprint] |
| **4. Hager / Berker** · `0009` / `0006` | 6.5% Hager and 5.0% Berker in the project study. **TXA/TXM** switch and blind, heating, **Berker B./K./Q.** KNX buttons and room controls, domovea where it exposes KNX functions. [Hager actuators] · [Berker sensors] · [HA domovea thread] | Hager **536 / 492**, Berker **453 / 378**. Spot checks match Hager's **TXA608D** to one number and Berker's **756627xx** to one. The support archive separates older Hager and Berker packages, including the old Berker ETS3 database. [Hager product] · [Berker product] · [Hager archive] | Public [complete ETS5 database] labeled catalogue program from May 2021, with [per-product sources] and a historical archive. | **Blocked.** “die Produktdatenbank oder Applikationssoftware in einem nicht von der KNX anerkannten Software-Werkzeug zu verwenden” is explicitly prohibited by §2. The standalone parser needs a separate permission route. **Hold.** [Database license] |
| **5. Schneider Electric / Merten** · `0064` / `000C` | 4.7% Schneider and 5.1% Merten in the project study. Prioritize **System M/System Design KNX** buttons, Multi-Touch Pro, **SpaceLogic KNX** switching/blind and heating, and installed ARGUS presence/motion. [Merten KNX range] · [Project study by category] | Schneider **188 / 149**, Merten **442 / 228**. 37 and 16 numbers respectively had SKU hits in the 2026 Merten catalogue. The ARGUS generations in the project study need SKU-specific lifecycle checks against that catalogue. [Merten 2026 catalogue] | Public `.knxprod` listings [by part number on se.com]. Schneider's [support note] directs readers to product pages. No current DACH complete database verified. | **Blocked on se.com.** §4 permits consultation only within its stated license and says “keinerlei Reproduktionen dieser Website oder eines Teils davon oder ihres Inhalts auf jeglichen Medien vorzunehmen” without permission, outside the stated private exception. This conflicts with republishing downloaded KO names. A product-specific grant or alternative manufacturer-approved route would resolve this. **Hold.** [German site terms] |
| **6. Zennio** · `0071` | 6.7% in the project study, with EyeZen and MAXinBOX in category rankings. **MAXinBOX/MINiBOX**, **ALLinBOX**, **Tecla and Z35/Z50**, **QUAD**, **EyeZen** and heat/cool controls are relevant in homes. [Current multifunction actuators] · [HA home installation] | **311 / 309**. Six current examples match across MAXinBOX 24 v2, 16 v4, 8 v4, 66 v3 and 1212, and MINiBOX 40 v3. Zennio labels the original QUAD discontinued and points to its replacement. [Current actuator list] · [QUAD lifecycle] | Public [application-program repository] and per-product ETS tabs with old versions. A single complete archive was not identified. | **Blocked for automation.** The site prohibits “Employing automated data extraction tools (scraping, bots) without prior express written authorization.” It also restricts transformation of protected site content. **Hold.** [Legal notice §2] |
| **7. Theben** · `0048` | 1.9% in the project study. **MIX2/FIX**, **iON**, field-mounted **DU/JU/HM**, **theRonda/theMura**, **Meteodata** and room climate cover common home needs. Separate the ETS S-Mode range from LUXORliving-only products. [Theben KNX range] · [HA Theben RF thread] | **215 / 192**. 119 numbers had SKU hits in the manufacturer's 2026 Spanish catalogue, a regional cross-check. The German range confirms the pilot families. Off-list older products remain unclassified. [Theben 2026 catalogue] · [German KNX range] | Public **KNXprod-KNX Database (All Products)** on the [training case page], plus product-specific files. Its separate link to acquire an ETS license concerns commissioning. | **Unclear.** The listing says “KNXprod-KNX Database (All Products)”. The linked sales terms address supply and warranties. No ETS download-specific grant for the proposed fields was found. **A.** [Training case page] · [Theben sales terms] |
| **8. Siemens** · `0001` | 3.1% in the project study. Focus residential **GAMMA** N 53x switch, blind, dimmer, flush switch/binary inputs and room units. Desigo, commercial building management and regional HVAC ranges are outside this batch. [GAMMA 2026 catalogue] | **394 / 367**. Three N 53x switching application numbers match the current 4-, 8- and 12-output families. Historical instabus SKUs such as `5WG1 522-1AB02` occur in the old ETS3 listing and need separate lifecycle checks. [N 53x manual] · [Historical listing] | Public [2023 complete GAMMA databases] and [per-product search], with older ETS exports. The bulk page identifies its publication year, so check the product search for newer changes. | **Blocked.** The linked Siemens terms forbid “Text- oder Data-Mining zu betreiben” and expressly include automated scraping and data extraction from Digital Services. They also limit use and separation of parts of software. **Hold.** [GAMMA download footer] · [Siemens terms §4 and §6] |
| **9. Feller** · `001E` | 2.1% in the project study. Switzerland priority for **EDIZIO/Design KNX**, RGB Secure buttons, room controls, installed **pirios KNX** and switch/blind actuators. Feller is in the Swiss KNX directory and describes residential accessibility projects. [Swiss directory] · [Feller KNX range] · [RGB Secure] | **156 / 83**. The official 2026 price list confirms current ranges. Two DALI numbers match `36163-01-A.REG` and `36163-02-A.REG` in Feller's system documentation and product records. Keep old pirios generations separate pending exact order-number and availability checks. [Feller price list] · [Feller DALI product records] | Official [Download Center] and ETS Online Catalogue per the [Feller KNX system documentation, p. 94]. The public web catalogue is JavaScript-driven. A current full archive and the final link's access conditions were not verified. | **Blocked on the Feller website route.** §4 says “keinerlei Reproduktionen dieser Website oder eines Teils davon oder ihres Inhalts auf jeglichen Medien vorzunehmen” without permission outside the stated private exception. This conflicts with publishing copied names. The ETS Online Catalogue route has separate terms to check. **Hold.** [Feller imprint and website terms] |
| **10. Elsner Elektronik** · `00C9` | Specialist with several products in the residential weather survey. Start with **Windancer**, **Suntracer** residential models, **P04/P03** installed weather sensors and **Cala/eTR** indoor climate. Windancer 2.0 already advertises Smart Linking and semantic assignments. Inspect those before adding fallback mappings. [Weather survey] · [Windancer residential use] | **202 / 194**. 65 numbers had SKU hits in the November 2026 price list. The price list carries some P03 items as replacements. Treat them as support cases where the listed SKU is a spare. [Elsner price list] | Public individual catalogue pages provide product documents and downloads. Elsner describes the ETS file on the **Downloads** tab in the [Windancer commissioning manual, p. 10]. The [service hub] also offers price and product-marketing files. No whole ETS database verified. | **Unclear.** “© 2026 Elsner Elektronik GmbH” is the public notice. The sales terms reserve rights in supplied materials and the service hub's image-use guidance covers images. The ETS metadata reuse terms remain unclear. **B.** [Service hub] · [Elsner sales terms] |
| **11. Steinel** · `008E` | Residential specialist for discreet ceiling sensors and outdoor detection. **IR Quattro MICRO**, **True Presence** and **sensIQ/iHF**. The Austrian home-building forum discusses True Presence alongside OpenKNX presence modules. [Austrian presence thread] · [Steinel KNX range] | **54 / 54**. Two IR Quattro MICRO / True Presence numbers matched the current product examples, and the same True Presence EAN is listed for another indexed number. Recheck old Gen 3000/Control PRO separately. [IR Quattro MICRO] · [True Presence] | Public [KNX software portal] by EAN or product name. Its selection UI can package multiple files. Individual product pages list downloads. No published full ETS archive verified. | **Unclear.** The imprint states “© Copyright”. The product page and download portal give no express ETS metadata reuse terms. **B.** [Steinel imprint] |
| **12. B.E.G.** · `00C8` | Added because **PD11-DX** appears in the 1Home occupancy ranking and small ceiling sensors matter in private rooms. Prioritize **PD11 Flat**, PD2 and corresponding KNX Secure detectors where the housing or detection area suits homes. [Project study, occupancy] · [PD11] | **51 / 46**. 24 numbers had SKU hits in the 2026 catalogue. Older PD11 generation files remain public, including an ETS3/4 entry. Verify current-versus-legacy SKUs separately. [2026 product catalogue] · [PD11] | Public product pages have a **KNX Produktdatenbank** download, with an additional [media center] and ETS descriptions. No complete public database verified. | **Unclear.** PD11 says “Die Produktdatenbank zum Importieren in die ETS-Datenbank kann von der B.E.G.-Homepage heruntergeladen werden.” The statement covers ETS import and gives no reuse grant. **B.** [PD11 download notice] · [B.E.G. imprint] |
| **13. Weinzierl** · `00C5` | Specialist for **IP Interface 731/732 and secure successors**, IP routers, USB sticks and TP/RF couplers. The 731 appears in separate HA setup and troubleshooting threads. Include compact **KNX IO** only where application semantics exist. [HA 731 setup] · [HA Weinzierl troubleshooting] · [Weinzierl range] | **87 / 84**. 57 numbers had SKU or model hits in the product catalogue. Reconcile catalogue model 731 and newer secure models individually. A listed predecessor or retained download alone gives no retirement date. [Device catalogue] | Public [download matrix] offers per-device ETS data, also linked from product pages. Site navigation has a separate login and the ETS links are visible on the public page. No full database verified. | **Unclear.** “Copyright © 2026 Weinzierl Engineering GmbH.” The public download page gives no extraction or redistribution grant. **B.** [Weinzierl imprint] |
| **14. Enertex** · `00A6` | Smaller DACH specialist for **KNX SmartMeter²**, **960³** supplies, **IP Secure** interfaces, **LED Dimmsequenzer** and **ViTa**. An Austrian home-build thread specifies Enertex 1173 and 1168. [Enertex range] · [Austrian component thread] | **19 / 19**. At least 12 numbers match current download or product-list SKUs. The vendor archives SynOhr, 960 v1/v2 and early IP products. Exclude old 960 `0003` from the current count even though the next generation shares its base order number. [Current downloads] · [Enertex archive] | Public [per-product ETS downloads] and an archive. No full database or account requirement shown. | **Unclear.** The current download page describes the file as “ETS Applikation”. The public source lists ETS packages and version notes, with no reuse grant for the extracted fields. **C.** [Download notes] · [Enertex legal contact page] |
| **15. Lingg & Janke** · `00E1` | Smaller specialist for **Exclusiv 55** switches, secure relay/blind and push-button interfaces, and **Smart Metering** for electricity, water and heat. Direct residential adoption evidence is sparse compared with Gira/JUNG. [Current products] · [Specialist distributor] | **52 / 49**. 27 numbers had SKU hits against the 2026 price list. Verify older quick/eco+ and standard products individually against the current Secure portfolio. [2026 price list] | Public [Lingg & Janke ETS downloads], with separate Secure, standard, quick/eco+ and Smart Metering listings. The standard listing offers individual device files. No complete current archive verified. | **Unclear.** The legacy KNX Quick imprint limits “Verwertung außerhalb der Grenzen des Urheberrechtes” without written consent. Its scope is the Quick site and it supplies no permission for the main ETS download route. **C.** [Quick imprint] · [Main imprint] |
| **16. Basalte** · `0081` | Premium residential specialist. Added because the wall-control survey names **Sentido** and two **Auro** variants occur in the project study's motion ranking. **Deseo** and **Fibonacci** are part of the same high-end wall-control segment. [Wall-control survey] · [Project study by category] · [Austrian distributor] | **8 / 6**. Auro and Sentido SKUs have current listing evidence, with older variants in the index. Current application subtotal unverified across generations. [Sentido registry] · [Deseo range] | [Basalte World] is the identified manufacturer route for professional resources. The [Auro manual] is public. Current ETS application files were not verified on the public product pages. | **Blocked on the professional portal.** “Log in to discover basalte.world.” The sales terms separately cover webshop accounts. An ungated first-party ETS payload and permission for publication remain unverified. **Hold.** [Basalte World] · [Basalte sales terms §5] |
| **17. Interra** · `0107` | Added because **ITR415** appears in the project study's occupancy ranking and Interra has an Austrian catalogue. The **ITR415 presence** and **iSwitch** controls have residential uses. [Project study, occupancy] · [KNX registry] · [Austrian catalogue] | **64 / 59**. One ITR415 family match confirmed against the current registry and range. Current and retired actuator/SKU totals remain open. [Current sensor range] | The official [all-ETS database page] points to a Google Drive folder. [Product documentation] and product pages also provide individual ETS software. The folder listing was readable without signing in and displayed individual `.knxprod` files. | **Unclear.** “Alle Rechte vorbehalten.” The Austrian imprint reserves rights and the global product documentation page does not specify extraction or reuse rights. **Later.** [Interra Austrian imprint] |
| **18. Insta** · `000A` | Its [OEM portfolio] covers residential switch, blind, dimming, heating, DALI and button interfaces under customers' labels. Prioritize the retail brand and its native application identity where customers encounter the device. | **86 / 60**. 13 numbers have references matching the current OEM listing, including one indexed placeholder. Insta lists earlier DMX and DALI gateways in its explicit product archive. A match does not establish a public source under `000A`. [OEM catalogue] · [Insta archive] | [Insta downloads] offers selected archived software and [current OEM pages] list product references. No comprehensive public current `000A` package verified. Seek a direct manufacturer source for current Insta-ID applications. | **Blocked for publishing website-derived content.** “Vervielfältigung in jeglicher Art und Form ist ohne unser ausdrückliches und schriftliches Einverständnis nicht gestattet.” Current payload access is unresolved. **Hold.** [Insta imprint] |

Percentages in the table come from the [1Home project study]. The inventory groups
retail brands for planning while retaining distinct identities for ETS matching.
It excludes separately indexed ABB Elettrocondutture (`000E`, 17), ABB Schweiz
CMC (`001D`, 32), ABB Xiamen (`0225`, 1), Siemens HK/China (`00CA`, 2),
Siemens HVAC (`00FD`, 96) and Schneider Electric MG (`00F9`, 109) from the
DACH private-home batch totals.

## Batches and expected reuse

Start the ten vendors below in three batches as their download and publication
terms clear. Each batch starts with one current product per family and a known
installed predecessor where availability and rights allow. Focus on the normal
switch, blind, dimming, heating and input modes first. Confirm the native ref,
selector and parameter domain against each ETS generation. The [MDT plan]
documents the applicable pilot and archive workflow.

| Batch | Manufacturer | Expected pilot families and reuse candidates |
| --- | --- | --- |
| **A** | Gira | Tastsensor 4 and installed Tastsensor 3, switch/blind combination actuators, heating and DALI Colour. Reuse `input.light-switch`, `input.light-dim`, `input.blind`, and `actuator.switch` / `actuator.blind`. Use `mdt/switch-paired`, `mdt/blind-flat` and `mdt/heating-valve` as layout templates. Check the existing `gira/dali-output` bindings before expanding DALI coverage. |
| **A** | JUNG | F 40/F 50 and F 10, LS TOUCH, switch/blind actuators and floor heating. Compare against Gira and the MDT `button-55-key`, `button-55-rocker` and `heating-valve` layouts. Reuse the switch, dim, blind and heat/cool library profiles by behavior. |
| **A** | ABB / Busch-Jaeger | SA/S Combi and Standard, JRA/S, Tenton and SmartTouch. Reuse `actuator.switch`, `actuator.blind` and the input profiles. Compare `mdt/switch`, `mdt/blind`, `mdt/button-climate` and MDT's DALI guard patterns against ABB/BJE's own layouts. Review energy sensing separately on supported relays. |
| **A** | Theben | MIX2/FIX switch, blind, dim and heating, iON controls and theRonda/theMura occupancy. Compare `mdt/switch`, `mdt/blind`, `mdt/heating-valve` and `mdt/presence-occupancy` with native module layouts. Reuse `actuator.dim`, both actuator heating profiles and `sensor.occupancy` where DPTs and modes fit. |
| **B** | Elsner | Windancer, Suntracer and Cala/eTR. Model legacy weather variants only after confirming native semantics on current releases. Compare `mdt/weather-facade-station`, `mdt/weather-rain` and MDT climate modules. Reuse wind speed, wind alarm, rain, outdoor temperature/illuminance and room-climate library profiles. |
| **B** | Steinel | IR Quattro MICRO, True Presence and residential outdoor movement. Compare `mdt/presence-occupancy`, `mdt/presence-illuminance` and MDT constant-light modules. Reuse `sensor.occupancy` and `sensor.illuminance`. Confirm occupancy versus motion, light-threshold gates and nighttime objects separately. |
| **B** | B.E.G. | PD11 Flat/PD2 and current Secure replacements. Reuse `sensor.occupancy` and `sensor.illuminance` using MDT presence module patterns. Verify constant-light outputs and alternate refs on each ETS generation. |
| **B** | Weinzierl | 731-series IP interfaces, Secure routers/USB sticks and couplers first, then KNX IO relay and input devices. Use the MDT interface fingerprint approach for transport. Apply `gateway.diagnostics` only if a device exposes suitable KOs. Reuse `actuator.switch` and `input.push-button-raw` for compatible I/O. |
| **C** | Enertex | SmartMeter², supplies and infrastructure, LED Dimmsequenzer, ViTa. Use `mdt/energy-meter-consumption-total` and `mdt/led-tunable-white-standalone` as comparisons. Reuse `meter.electricity-import`, `actuator.dim` and `sensor.occupancy` where roles match. |
| **C** | Lingg & Janke | Exclusiv 55 and secure binary interfaces, switch/shutter actuators and electricity meters. Compare `mdt/button-55-key`, `mdt/binary-input-contact`, `mdt/switch` and `mdt/blind`. Reuse `input.push-button-raw`, `actuator.switch`, `actuator.blind` and `meter.electricity-import` where the required measurements exist. |

The [profile library] is directly reusable when the same roles and function
semantics apply. MDT module YAML binds native ETS layouts. Treat it as a
template until IDs, active references and guards match across the selected
products and versions. For known OEM relatives, compare the ETS layouts before
sharing module definitions. Preserve separate manufacturer/application identities
and apply the existing same-version build evidence rules within each identity.

Prioritize Hager / Berker and Zennio for source permission requests, then
Schneider / Merten, Siemens and Feller. If those routes clear, take Hager and
Schneider alongside the next switch, blind and wall-control work, Zennio
alongside the next multifunction/room-control work, and Feller in a Switzerland
pilot. Limit any follow-up batch to four vendors. Ask about local parsing and
publication of IDs, numbers, DPTs, flags, domains and short KO names explicitly.
Raw ETS files and manufacturer help text remain local under the existing
repository rules. The fingerprint exception in [LICENSE-DATA] remains in force.

## Reproduce the index counts

Set `catalog` to the owner's `alternative_catalog_54032973075f93e9f5ca.json.gz`.
The array in the count expression can be narrowed to one manufacturer. Product
checks use the public listings cited in the table and require a separate SKU join.

```sh
zcat "$catalog" | jq -r '
  [.index.entries[] as $entry | $entry.programs[]?
   | select(.manufacturerId | IN(
       "0001","0002","0004","0006","0007","0008","0009","000A","000C","001E",
       "0048","0064","0071","0081","008E","00A6","00C5","00C8","00C9","00E1","0107"))
   | select((.applicationNumber | type) == "string" and (.version | type) == "string")
   | select((.applicationNumber | test("^[0-9A-Fa-f]{4}$"))
         and (.version | test("^[0-9A-Fa-f]{2}$")))
   | {manufacturerId, applicationNumber: (.applicationNumber | ascii_upcase),
      version: (.version | ascii_upcase), format: $entry.fileType}]
  | group_by(.manufacturerId)[]
  | .[0].manufacturerId as $id
  | group_by(.applicationNumber)
  | map(max_by(.version).version as $latest | map(select(.version == $latest)))
  | [$id, length, (map(select(any(.[]; .format == "knxprod"))) | length)]
  | @tsv'
```

[DALI mapping]: ../../modules/gira/dali-output/module.yaml
[MDT plan]: 2026-12-11-mdt-family-coverage.md
[profile library]: ../../library/profiles.yaml
[LICENSE-DATA]: ../../LICENSE-DATA
[1Home project study]: https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=3
[1Home wall-control survey]: https://www.1home.io/blog/best-push-buttons-for-your-new-smart-home-survey-results/
[Wall-control survey]: https://www.1home.io/blog/best-push-buttons-for-your-new-smart-home-survey-results/
[Project study by category]: https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=4
[Project study, occupancy]: https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=8
[KnowNX residential selection guide]: https://www.knownx.de/knx-hersteller
[KNX Germany member list]: https://www.knx.de/knx-deutschland/mitglieder.html
[Munich home case study]: https://knx.org/de/node/101097
[Munich case]: https://knx.org/de/node/101097
[Swiss KNX directory]: https://www.knx.ch/wAssets/docs/bus-news/busnews-bibliothek/2025-03-KNX-busNEWS.pdf#page=34
[Swiss directory]: https://www.knx.ch/wAssets/docs/bus-news/busnews-bibliothek/2025-03-KNX-busNEWS.pdf#page=34
[Current KNX range]: https://partner.gira.de/systeme/knx-system/details.html
[HA Gira thread]: https://community.home-assistant.io/t/home-assistant-with-gira-knx-system/767168
[Assortment]: https://www4.gira.com/data3/212963_Gira-Sortimentsuebersicht-2025_CH.pdf#page=121
[Product files]: https://partner.gira.de/service/download/index.html?id=3456
[Gira ETS download hub]: https://partner.gira.de/service/download/index.html?id=1044
[Gira imprint]: https://partner.gira.de/impressum.html
[AppShop terms]: https://partner.gira.de/agb/nutzungsbedingungen-und-allgemeine-verkaufsbedingungen.html
[JUNG KNX catalogue]: https://www.jung-group.com/de-DE/Katalog/KNX/Produkte/
[Current manual sensors]: https://www.jung-group.com/de-DE/Katalog/KNX/Manuelle-Sensoren/Produkte-manuelle-Sensoren/
[Discontinued products]: https://www.jung-group.com/de-DE/Katalog/Auslaufartikel/
[KNX 2900 page]: https://www.jung-group.com/de-DE/downloads/product/KNX2900
[JUNG imprint]: https://www.jung-group.com/de-DE/Weitere-Informationen/Impressum/
[JUNG sales terms]: https://www.jung-group.com/de-DE/Weitere-Informationen/Verkaufs-und-Lieferbedingungen/
[ABB i-bus range]: https://new.abb.com/low-voltage/products/building-automation/product-range/abb-i-bus-knx
[Busch residential panel launch]: https://www.busch-jaeger.de/news-presse/newsdetail/busch-jaeger-senkt-die-huerden-fuer-knx-neue-panels-passen-in-standard-unterputzdosen
[HA Powernet thread]: https://community.home-assistant.io/t/how-to-use-bje-6133-as-an-interface-to-knx-powerline/592987
[ABB 2026 price list]: https://library.e.abb.com/public/8d83b44232504887b01bbe300ca913f0/9AKK108469A2389_de_L_ABB%20KNX%20-%20Product%20range%20overview.pdf
[Busch SmartTouch 7]: https://www.busch-jaeger.de/online-katalog/detail/2CKA006136A0203
[Busch archive example]: https://www.busch-jaeger.de/online-katalog/archiv/detail/2CKA006136A0184
[Busch software]: https://www.busch-jaeger.de/software
[ABB support]: https://abb-elsupport.nl/technische-vragen-antwoorden-en-offertes/knx/inbedrijfsstelling-en-updates/waar-kan-ik-de-meest-recente-ets-applicaties-vinden-voor-mijn-abb-i-bus-knx-componenten/
[ABB site terms]: https://www.abb.com/global/en/company/provider-information
[Busch imprint]: https://www.busch-jaeger.de/impressum
[Hager actuators]: https://hager.com/de/katalog/gebaeudesystemtechnik-knx/aktoren
[Berker sensors]: https://hager.com/de/katalog/gebaeudesystemtechnik-knx/sensoren/tastsensoren-berker
[HA domovea thread]: https://community.home-assistant.io/t/home-assistant-hager-domovea-integration/927413
[Hager product]: https://hager.com/de/katalog/produkt/txa608d-schalt-jal-aktor-8-4f-knx-easy-16a-c-l
[Berker product]: https://hager.com/de/katalog/produkt/75662770-tastsensor-2f-m-rtr-displ-k-1
[Hager archive]: https://hager.com/de/support/downloads/archiv-knx-einzel-und-gesamtdatenbanken
[Complete ETS5 database]: https://hager.com/de/support/downloads/knx-gesamt-produktdatenbank
[Database license]: https://hager.com/de/support/downloads/knx-gesamt-produktdatenbank
[Per-product sources]: https://hager.com/de/support/downloads
[Merten KNX range]: https://www.merten.de/produkte/knx/knx-produkte.html
[Merten 2026 catalogue]: https://www.merten.de/fileadmin/import/files/katalog/ZXKATALOGMR2026_Mediathek.pdf
[By part number on se.com]: https://www.se.com/de/de/download/document/MTN6215-0410S_ETS5/
[Support note]: https://www.se.com/es/es/faqs/FA323122/
[German site terms]: https://www.se.com/de/de/about-us/legal/term-of-use/
[Current multifunction actuators]: https://www.zennio.com/products/knx/actuators/multifunction-actuators/
[Current actuator list]: https://www.zennio.com/products/knx/actuators/multifunction-actuators/
[HA home installation]: https://community.home-assistant.io/t/connect-knx-zennio-hub-to-home-assistant/710135
[QUAD lifecycle]: https://www.zennio.com/product/quad/
[Application-program repository]: https://www.zennio.com/application-program-repository/
[Legal notice §2]: https://www.zennio.com/legal-details/
[Theben KNX range]: https://www.theben.de/loesungen/knx-systeme/knx-produkte/
[German KNX range]: https://www.theben.de/loesungen/knx-systeme/knx-produkte/
[HA Theben RF thread]: https://community.home-assistant.io/t/theben-du-1-s-rf-knx-control-from-hass/868654
[Theben 2026 catalogue]: https://www.theben.es/assets/PDF/SPANISCH/THEBEN-Produktkatalog-2026-ES-Download.pdf
[Training case page]: https://www.theben.de/de/ausbildungskoffer-knx-9070277
[Theben sales terms]: https://www.theben.de/assets/AGB-DE-10-2026.pdf
[GAMMA 2026 catalogue]: https://sid.siemens.com/v/u/A6V11881305
[N 53x manual]: https://sid.siemens.com/v/u/A6V15749685
[Historical listing]: https://knx-td.sihub.siemens.com/en/pdb/contents_pdb_e_vd3.htm
[2023 complete GAMMA databases]: https://knx-td.sihub.siemens.com/produktdb_de_2023.htm
[GAMMA download footer]: https://knx-td.sihub.siemens.com/produktdb_de_2023.htm
[Per-product search]: https://knx-td.sihub.siemens.com/search_find_en.htm?db=both
[Siemens terms §4 and §6]: https://www.siemens.com/de-de/terms-of-use/
[Feller KNX range]: https://www.feller.ch/de/connected-buildings/knx
[RGB Secure]: https://www.feller.ch/de/news/feller-knx-taster-rgb-secure
[Feller price list]: https://mam.feller.ch/Technische%20Dokumentationen/66.KNX-D.2602_Preisliste.pdf
[Download Center]: https://online-katalog.feller.ch/de/download-center?menu=111
[Feller KNX system documentation, p. 94]: https://mam.feller.ch/Technische%20Dokumentationen/62.KNX-D.2601.pdf#page=94
[Feller imprint and website terms]: https://www.feller.ch/de/impressum
[Weather survey]: https://www.1home.io/blog/knx-weather-station-survey-results/
[Windancer residential use]: https://www.elsner-elektronik.de/de/windancer-2-0-gps-knx-sec-wetterstation
[Elsner price list]: https://info.elsner-elektronik.de/hubfs/Preise/ElsnerPreise.pdf
[Windancer commissioning manual, p. 10]: https://info.elsner-elektronik.de/hubfs/Produktdaten/71238-39_Windancer_2-0_KNX_sec_Handbuch.pdf#page=10
[Service hub]: https://www.elsner-elektronik.de/de/downloads
[Elsner sales terms]: https://www.elsner-elektronik.de/de/agb
[Austrian presence thread]: https://www.energiesparhaus.at/forum/84654_2
[Steinel KNX range]: https://www.steinel.de/de/systeme/knx/
[IR Quattro MICRO]: https://www.steinel.de/en/group/sensors/presence-detectors/passive-infrared/ir-quattro-micro-6m-064129.html
[True Presence]: https://www.steinel.de/en/group/sensors/smart-space-sensors/true-presence/true-presence-068516.html
[KNX software portal]: https://www.steinel.de/index.php?cat=1&cl=LaudertDownloadPortal&doctype=0e5f3fdf1096f1121c444c1639f09a72&lang=0
[Steinel imprint]: https://www.steinel.de/en/imprint/
[PD11]: https://www.beg-luxomat.com/de/produkte/details/PD11-KNX-FLAT-DE-92893/
[PD11 download notice]: https://www.beg-luxomat.com/de/produkte/details/PD11-KNX-FLAT-DE-92893/
[2026 product catalogue]: https://www.beg-luxomat.com/files/downloads/de_DE/download-infomaterial/content/51826_Katalog_2026_DE.pdf
[Media center]: https://www.beg-luxomat.com/de/media-center/downloads/
[B.E.G. imprint]: https://www.beg-luxomat.com/de/impressum/
[HA 731 setup]: https://community.home-assistant.io/t/knx-looking-for-basic-step-by-step-guide/63503
[HA Weinzierl troubleshooting]: https://community.home-assistant.io/t/problems-with-weinzierl-knx-ip-interface-after-ha-upgrade-to-2023-07-1/591041
[Weinzierl range]: https://weinzierl.de/de/produkte/
[Device catalogue]: https://weinzierl.de/images/download/products/weinzierl-geraete.pdf
[Download matrix]: https://weinzierl.de/de/download/
[Weinzierl imprint]: https://weinzierl.de/de/impressum/
[Enertex range]: https://www.enertex.de/d-produkte.html
[Austrian component thread]: https://www.energiesparhaus.at/forum-knx-komponentenauswahl/81354
[Current downloads]: https://www.enertex.de/d-downloads.html
[Per-product ETS downloads]: https://www.enertex.de/d-downloads.html
[Download notes]: https://www.enertex.de/d-downloads.html
[Enertex archive]: https://www.enertex.de/d-downloads-archiv.html
[Enertex legal contact page]: https://www.enertex.de/d-kontakt.html
[Current products]: https://lingg-janke.de/produkte/
[Specialist distributor]: https://www.futurasmus-knxgroup.com/producto.php?cod_producto=9850
[2026 price list]: https://www.lingg-janke.de/wp-content/uploads/2026/02/Lingg-Janke-uebersichtspreisliste-de-2026.pdf
[Lingg & Janke ETS downloads]: https://lingg-janke.de/support/ets-produktdatenbanken/
[Quick imprint]: https://www.knx-quick.de/de/impressum.html
[Main imprint]: https://lingg-janke.de/impressum/
[Austrian distributor]: https://www.siblik.com/fileadmin/mam/medias/docus/59/BAS200-02_BAS201-xx_BAS202-xx_SENTIDO%20KNX_Beschreibung_EN_v2_0.pdf
[Sentido registry]: https://knx.org/devices/sentido-knx-v31
[Deseo range]: https://www.basalte.be/en/product/deseo
[Auro manual]: https://basalte.world/media/downloads/Controls/Auro_KNX/Auro_KNX_software_manual_EN.pdf
[Basalte sales terms §5]: https://www.basalte.be/assets/front/gdpr/basalte_general_terms_and_conditions_en.pdf
[KNX registry]: https://knx.org/devices/multi-presence-detector
[Austrian catalogue]: https://interratechnology.at/Fuer-Fachleute/Produktkataloge-Broschueren/
[Current sensor range]: https://www.interratechnology.com/products/knx-system-devices/knx-multi-sensor-series
[Product documentation]: https://www.interratechnology.com/downloads/product-documentation
[Interra Austrian imprint]: https://interratechnology.at/Impressum/
[OEM portfolio]: https://www.insta.de/products/white-label-oem
[OEM catalogue]: https://www.insta.de/products/knx
[Current OEM pages]: https://www.insta.de/products/knx-systemkomponenten
[Insta archive]: https://www.insta.de/service/downloads
[Insta downloads]: https://www.insta.de/service/downloads
[Insta imprint]: https://www.insta.de/impressum
[Basalte World]: https://basalte.world/de_DE/landing
[F 50 compact room controller]: https://www.jung-group.com/en-ASIA/downloads/product/LS5194KRMTSD
[Feller DALI product records]: https://mam.feller.ch/Technische%20Dokumentationen/62.KNX-D.2601.pdf#page=66
[All-ETS database page]: https://www.interratechnology.com/downloads/ets-database
[KNX-User-Forum presence discussion]: https://knx-user-forum.de/forum/%C3%B6ffentlicher-bereich/knx-eib-forum/931288-%C3%BCbersteuern-von-pr%C3%A4senzmelder
[OpenKNX presence documentation]: https://openknx.atlassian.net/wiki/spaces/OpenKNX/pages/98530/Pr%2Bsenzmodul
