# Curated KNX coverage for private homes

Start with Gira, JUNG, ABB / Busch-Jaeger and Theben. Batch A covers common wall
controls, room controls, lighting, shading, floor heating, presence and weather.
Batch B covers specialist products. Each row selects one order number and one
application version. New coverage grows through [contributions from device owners](../../CONTRIBUTING.md#add-your-own-device). Download the individual product
file for the selected order number and keep it local. Publish only the referenced
subset fingerprint alongside the original semantic mappings.

## How to read the shortlist

- **Relevance** describes an installed example, a family in the 1Home sample, or
  a residential use documented by the manufacturer. The 1Home project study
  samples its own customers worldwide. It supplies evidence for product families
  without establishing sales ranks for individual current DACH SKUs. [Project study](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=3) · [Wall-control survey](https://www.1home.io/blog/best-push-buttons-for-your-new-smart-home-survey-results/).
- **Version** is the highest indexed version attributable to that product/application
  in the local alternative-catalog snapshot of 25 November 2026. Applications and
  versions are hexadecimal. Model families, order-number patterns and distinct
  hardware revisions can share an application number. Check the full identity and
  version in the official file before creating a catalog entry. Where a product
  page lists several downloads, choose the named product or family file.
- **Access** was checked on public download pages. The eight pilot vendors remain
  unclear for reuse under the prior source and terms review. Confirm the basis
  for local parsing and publication before integrating their data.
- **Publication** depends on the referenced-subset fingerprint tooling documented
  in the [contribution guide](../../CONTRIBUTING.md#add-your-own-device). The
  assessment covers individual programs and versions. Raw product files and
  manufacturer text stay out of Git.

## Batch A

### Gira

ETS manufacturer `M-0008`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Wall control | Tastsensor 4.55 Komfort, 2-gang | `5046 00` | `1182` | `22` | System 55 wall control for lights, shading and scenes. Gira is the strongest wall-control brand in the 1Home survey after MDT. [Source](https://www.1home.io/blog/best-push-buttons-for-your-new-smart-home-survey-results/) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/504600) |
| Room panel | G1 XS, PoE version | `2073 12` | `F020` | `30` | The Munich home uses G1 panels on every floor. The XS is the selected current panel variant. [Source](https://www.knx.org/projects/einfamilienhaus-im-landkreis-munchen-0) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/207312) |
| Switch actuator | Standard 16-fold switch / 8-fold blind actuator | `5028 00` | `20DB` | `26` | The installed-project sample ranks Gira's earlier 16/8 combination. Start with the current standard cabinet model. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/502800) |
| Blind actuator | Flush-mounted 2-fold switch / 1-fold blind actuator | `5062 00` | `20DE` | `22` | One shutter and local binary inputs suit a single-room retrofit. Gira flush-mounted blind actuators appear in the installed-project sample. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/506200) |
| Dimmer | 4-fold Comfort dimming actuator | `2025 00` | `3030` | `23` | Central dimming for four independently wired lighting circuits in the Gira home range. [Source](https://partner.gira.de/systeme/knx-system/details.html) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/202500) |
| Heating actuator | 6-fold heating actuator with controller | `2139 00` | `20E0` | `22` | Six independent valve outputs cover a residential underfloor heating manifold. [Source](https://katalog.gira.de/de-DE/datenblatt/213900) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/213900) |
| Presence detector | Mini Comfort, white | `2222 530` | `A01A` | `23` | The Mini Comfort family ranks in the installed occupancy sample. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=8) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/2222530) |
| Weather station | Weather Station Plus | `2074 00` | `B00D` | `30` | The exact Plus model appears in the residential weather station survey. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/207400) |
| DALI gateway | DALI Gateway Colour, 1-fold | `2111 00` | `C031` | `22` | Single-line lighting gateway for a home with DALI dimming or colour. The repository already maps the two-line sibling. [Source](https://partner.gira.de/systeme/knx-system/details.html) | [Product downloads](https://katalog.gira.de/de-DE/datenblatt/211100) |
| Installed predecessor | Tastsensor 3 Komfort, 3-gang | `5133 00` | `10D7` | `11` | The 3-gang Comfort model ranks in the installed wall-control sample. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=4) | [Legacy .vd4](https://katalog.gira.de/de-DE/datenblatt/513300) |

The existing [Gira DALI module](../../modules/gira/dali-output/module.yaml)
supports the two-line sibling. Use it as a template after checking the one-line
application's refs. The Tastsensor 3 download is a legacy `.vd4`. Its listed
version came from indexed ETS data. Integration depends on an owner-provided
current-tool-compatible source.

### JUNG

ETS manufacturer `M-0004`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Wall control | F 10 Standard, 2-gang, LS/CD | `LSCD10721ST` | `1154` | `22` | JUNG is among the three leading wall-control brands in the home survey. F 10 is the current simple rocker option. [Source](https://www.1home.io/blog/best-push-buttons-for-your-new-smart-home-survey-results/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/LSCD10721ST) |
| Room controller | LS TOUCH with frame LS 990 | `LS 459 D 1S WW` | `5017` | `51` | Designed for individual rooms. Combines setpoint, lighting and shading control. [Source](https://www.jung-group.com/de-DE/Produkte/Systeme/KNX-Gebaeudetechnik/LS-Touch/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/LS459D1SWW) |
| Switch actuator | Secure 16-fold switch / 8-fold blind actuator | `230161SR` | `20D6` | `26` | JUNG's installed 16/8 REG generation ranks in the survey. This is the current Secure cabinet option. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/230161SR) |
| Blind actuator | 4-fold AC / 2-fold DC blind actuator | `2504 REGHE` | `20A8` | `12` | A dedicated four-drive cabinet unit for residential shading, within JUNG's published KNX range. [Source](https://www.jung-group.com/de-DE/Katalog/KNX/Produkte/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/2504REGHE) |
| Dimmer | 4-fold LED universal dimmer | `390041SR` | `3030` | `23` | Four LED lighting circuits fit a small central cabinet. [Source](https://www.jung-group.com/de-DE/Katalog/KNX/Produkte/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/390041SR) |
| Heating actuator | 6-fold heating actuator with controller | `360061SR` | `20E0` | `23` | Six heating zones suit a residential manifold and local room regulation. [Source](https://www.jung-group.com/de-DE/Katalog/KNX/Produkte/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/360061SR) |
| Presence detector | Mini Universal, alpine white | `3361-1 M WW` | `A011` | `13` | The Mini family appears in the installed occupancy sample. This indexed model still has an individual official file. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=8) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/3361-1MWW) |
| Weather station | Universal Weather Station | `2225 WSU` | `B00D` | `30` | The Universal family appears in the residential weather survey. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/2225WSU) |
| Installed predecessor | 8-fold switch / 4-fold blind actuator | `2308.16 REGHE` | `2080` | `12` | The REG 2006 line appears in the installed shading sample. This smaller sibling represents existing 8/4 cabinets. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://www.jung-group.com/de-DE/downloads/product/2308.16REGHE) |

Use the individual KNX product downloads. The newer
[Secure Mini presence detector](https://www.jung-group.com/de-DE/downloads/product/339001SLE)
has an official product file, but its identity and version were not verifiable
from this index. The listed Mini Universal covers the documented installed family.

### ABB / Busch-Jaeger

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Wall control | Busch-Tenton Gen. 2, 8-fold | `2CKA006330A0258` | `M-0007 / 4758` | `11` | Busch-Jaeger markets Tenton as a flexible wall control for lighting, scenes and shading. [Source](https://www.busch-jaeger.de/produkt/busch-tenton) | [Product downloads](https://www.busch-jaeger.de/online-katalog/detail/2CKA006330A0258) |
| Room controller | KNX flush-mounted room thermostat | `2CKA006134A0318` | `M-0007 / 0818` | `41` | Room-level heating and cooling control with local setpoint and display. [Source](https://www.busch-jaeger.de/online-katalog/detail/2CKA006134A0318) | [Product downloads](https://www.busch-jaeger.de/online-katalog/detail/2CKA006134A0318) |
| Switch actuator | SAH/S16.16.7.1 Combi | `2CDG110251R0011` | `M-0002 / A0D0` | `23` | The installed-project sample includes ABB multi-channel relays. Select the home-size switch/shade Combi. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=5) | [Product downloads](https://new.abb.com/products/2CDG110251R0011/sah-s16-16-7-1) |
| Blind actuator | JRA/S4.230.5.2 with travel detection | `2CDG110289R0011` | `M-0002 / B105` | `20` | The JRA/S family appears in the installed shading sample. Four 230 V outputs suit a small residential cabinet. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://new.abb.com/products/2CDG110289R0011/jra-s4-230-5-2) |
| Dimmer | UD/S4.315.2.1 LED dimmer | `2CKA006197A0057` | `M-0002 / 4A24` | `23` | Four dimmed LED circuits represent the ABB/BJE central lighting family. [Source](https://www.busch-jaeger.de/files/files_ONLINE/ReleaseNotes%20UD_Sx.315.2.x%20v019AKK108466A0107.pdf?download=1#page=3) | [Product downloads](https://new.abb.com/products/2CKA006197A0057/ud-s4-315-2-1) |
| Heating actuator | VAA/A6.24.2, 6-fold floor heating controller | `2CDG120061R0011` | `M-0002 / 490A` | `10` | Purpose-built six-zone controller for floor-heating manifolds. [Source](https://catalogo-generale.abb.com/abb-i-bus-knx/riscaldamento-ventilazione-e-condizionamento-dellaria/2CDG120061R0011) | [Product downloads](https://new.abb.com/products/2CDG120061R0011/vaa-a6-24-2) |
| Presence detector | Busch Mini Premium, white 6131/21-24 | `2CKA006132A0331` | `M-0007 / 3121` | `43` | Compact KNX ceiling detector with light control for individual rooms. [Source](https://www.busch-jaeger.de/produkt/busch-praesenzmelder-knx-mini) | [Product downloads](https://www.busch-jaeger.de/online-katalog/detail/2CKA006132A0331) |
| Weather unit | 6190/10-101 with separate sensor | `2CKA006190A0044` | `M-0007 / A09A` | `13` | The companion 6190/11-102 appears in the residential weather survey. The DIN-rail unit carries the ETS application. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://www.busch-jaeger.de/online-katalog/detail/2CKA006190A0044) |
| Installed predecessor | JRA/S8.230.2.1 with manual operation | `2CDG110122R0011` | `M-0002 / A067` | `14` | The installed sample includes two siblings in this eight-channel JRA/S generation. This representative has an ABB product download section. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=7) | [Product downloads](https://new.abb.com/products/2CDG110122R0011/jra-s8-230-2-1) |

ABB and Busch-Jaeger use distinct manufacturer IDs. On the
manufacturer product pages, use the product's **Downloads** section. Some sections
render the individual ETS entry in the interactive catalogue. Verify which
individual file is offered at acquisition before adding that row.

### Theben

ETS manufacturer `M-0048`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Wall control | iON 104 KNX | `4969234` | `0232` | `11` | Four-key wall control for ordinary lighting, shading and scenes. [Source](https://www.theben.de/unternehmen/news/theben-ion-knx-taster-und-raumcontroller/) | [Product downloads](https://www.theben.de/de/ion-104-knx-4969234) |
| Room controller | iON 108 KNX | `4969238` | `0238` | `22` | Display and room-temperature control for an individual room. [Source](https://www.theben.de/unternehmen/news/theben-ion-knx-taster-und-raumcontroller/) | [Product downloads](https://www.theben.de/de/ion-108-knx-4969238) |
| Switch actuator | RM 8 T KNX, FIX2 | `4940200` | `4940` | `13` | Eight relay outputs fit a small home distribution cabinet. [Source](https://www.theben.de/loesungen/knx-systeme/knx-produkte/) | [Product downloads](https://www.theben.de/de/rm-8-t-knx-4940200) |
| Blind actuator | JM 4 T 24V KNX, FIX2 | `4940260` | `4945` | `13` | Four outputs serve 24 V shutter or blind drives. The cabinet application is shared across listed hardware sizes. [Source](https://www.theben.de/de/jm-4-t-24v-knx-4940260) | [Product downloads](https://www.theben.de/de/jm-4-t-24v-knx-4940260) |
| Dimmer | DM 4 T KNX, FIX2 | `4940275` | `4947` | `12` | Four-channel LED dimming for separately wired rooms. [Source](https://www.theben.de/loesungen/knx-systeme/knx-and-led/) | [Product downloads](https://www.theben.de/de/dm-4-t-knx-4940275) |
| Heating actuator | HM 6 T KNX, FIX2 | `4940240` | `4944` | `14` | Six valve outputs address the rooms on a residential floor-heating manifold. [Source](https://www.theben.de/de/heizungs-und-klimaregelung-448-c/) | [Product downloads](https://www.theben.de/de/hm-6-t-knx-4940240) |
| Presence detector | theMura P180 2.20 KNX UP WH | `2069658` | `2055` | `18` | Flush wall format for presence-based lighting where ceiling installation is impractical. [Source](https://www.theben.de/de/themura-p180-220-knx-up-wh-2069658) | [Product downloads](https://www.theben.de/de/themura-p180-220-knx-up-wh-2069658) |
| Weather station | Meteodata 150 KNX | `1509207` | `0150` | `11` | Current all-in-one weather station for automated residential shading. The survey confirms adoption of the preceding 140 family. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://www.theben.de/de/meteodata-150-knx-1509207) |
| Retrofit dimmer | DU 1 S RF KNX | `4941671` | `1670` | `20` | Single-channel flush RF dimming. An owner discusses controlling this unit from Home Assistant. [Source](https://community.home-assistant.io/t/theben-du-1-s-rf-knx-control-from-hass/868654) | [Product downloads](https://www.theben.de/de/du-1-s-rf-knx-4941671) |
| Installed predecessor | Meteodata 140 basic KNX | `1409205` | `140B` | `13` | Owners describe installed 140 basic stations and compare them with the 140 S. [Source](https://www.loxforum.com/forum/eib-knx-schnittstelle/374344-empfehlung-wetterstation-knx) | [Product downloads](https://www.theben.de/de/meteodata-140-basic-knx-1409205) |

Use the **KNX-Datenbank** item for the selected row. For products that
share a programme, the individual archive can be named after the larger unit
in the family.

## Batch B

### Elsner

ETS manufacturer `M-00C9`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Weather station | Windancer KNX-GPS | `71236` | `10B5` | `10` | Windancer GPS appears in the home weather survey. The current 2.0 line advertises native semantics and can be evaluated separately. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://www.elsner-elektronik.de/de/windancer-knx-gps.html) |
| Weather station | Suntracer KNX sl light | `70155` | `1031` | `11` | Smaller sibling of the Suntracer family discussed in residential weather comparisons. [Source](https://www.1home.io/blog/knx-weather-station-survey-results/) | [Product downloads](https://www.elsner-elektronik.de/de/suntracer-knx-sl-light.html) |
| Wind sensor | Windancer basic W KNX sec, white | `71290` | `10CF` | `11` | Compact wind monitoring for shading and awning protection. [Source](https://www.elsner-elektronik.de/de/news-2026-08-20_windancer-basic-w) | [Product downloads](https://www.elsner-elektronik.de/de/windancer-basic-w-knx-sec.html) |
| Room controller | KNX eTR 101, white | `70650` | `107C` | `20` | Local room setpoint control in Elsner's residential wall-control range. [Source](https://www.elsner-elektronik.de/de/knx-taster-der-etr-serie-machen-haustechnik-intuitiv-zugaenglich) | [Product downloads](https://www.elsner-elektronik.de/de/knx-etr-101.html) |
| Wall control | Cala KNX T 101, white | `70980` | `10A4` | `20` | Temperature and wall controls fit standard switch frames in homes. [Source](https://www.elsner-elektronik.de/de/news-2024-11-14-serie-cala-intelligente-knx-taster-fuer-ihr-smartes-gebaeude) | [Product downloads](https://www.elsner-elektronik.de/de/cala-knx-t-101.html) |

Windancer 2.0 advertises [native Smart Linking and semantic assignments](https://www.elsner-elektronik.de/de/windancer-2-0-gps-knx-sec-wetterstation).
Check the manufacturer's own semantics before considering a fallback mapping
for that generation.

### Steinel

ETS manufacturer `M-008E`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Presence detector | True Presence KNX, flush, white | `056339` | `7079` | `10` | True Presence is discussed in the Austrian residential comparison. [Source](https://www.energiesparhaus.at/forum/84654_2) | [Product downloads](https://www.steinel.de/en/group/sensors/smart-space-sensors/true-presence/true-presence-056339.html) |
| Presence detector | IR Quattro MICRO 6 m KNX, white | `064129` | `7182` | `31` | Small visible lens suits residential ceilings and moisture-prone rooms. [Source](https://www.steinel.de/en/group/sensors/presence-detectors/passive-infrared/ir-quattro-micro-6m-064129.html) | [Product downloads](https://www.steinel.de/de/group/sensorik/praesenzmelder/passiv-infrarot/ir-quattro-micro-6m-064129.html) |
| Outdoor motion | sensIQ S KNX V3.1, anthracite | `059583` | `7177` | `31` | Outdoor lighting control for house entrances and paths. [Source](https://www.steinel.de/de/group/sensorik/bewegungsmelder/aussenmelder/sensiq-s-059583.html) | [Product downloads](https://www.steinel.de/de/group/sensorik/bewegungsmelder/aussenmelder/sensiq-s-059583.html) |

Use the product's **Downloads** or the
[KNX software portal](https://www.steinel.de/index.php?cat=1&cl=LaudertDownloadPortal&doctype=0e5f3fdf1096f1121c444c1639f09a72&lang=0)
with the exact article number. The index lists these models by EAN. Check both
identifiers on the product page when matching the file.

### B.E.G.

ETS manufacturer `M-00C8`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| Presence detector | PD11-KNXs-FLAT-DX-DE | `93523` | `2720` | `71` | PD11-DX appears in the installed occupancy rankings. This is its Secure family representative. [Source](https://knxtra.co.nz/wp-content/uploads/2024/07/most-popular-knx-devices-en-1.pdf#page=8) | [Product downloads](https://www.beg-luxomat.com/de/produkte/details/PD11-KNXs-FLAT-DX-DE-93523/) |
| Presence detector | PD11-KNXs-FLAT-ST-DE | `93522` | `2721` | `71` | Low-profile Secure presence detector for a discreet ceiling position with simpler functions. [Source](https://knx-user-forum.de/forum/%C3%B6ffentlicher-bereich/knx-eib-forum/931288-%C3%BCbersteuern-von-pr%C3%A4senzmelder) | [Product downloads](https://www.beg-luxomat.com/de/produkte/details/PD11-KNXs-FLAT-ST-DE-93522/) |
| Outdoor motion | RC-plus next N 230 KNX-DX, black | `93395` | `2720` | `60` | Outdoor motion and brightness control for entrances and paths. It shares the application number with a different sensor generation. [Source](https://www.beg-luxomat.com/de/produkte/details/RC-plus-next-N-230-KNX-DX-93395/) | [Product downloads](https://www.beg-luxomat.com/de/produkte/details/RC-plus-next-N-230-KNX-DX-93395/) |
| Installed predecessor | PD11-KNX-FLAT-DE | `92893` | `2720` | `50` | Older flush ceiling model in the same PD11 line. Retain the version boundary when handling an owner's ETS file. [Source](https://knx-user-forum.de/forum/%C3%B6ffentlicher-bereich/knx-eib-forum/931288-%C3%BCbersteuern-von-pr%C3%A4senzmelder) | [Product downloads](https://www.beg-luxomat.com/de/produkte/details/PD11-KNX-FLAT-DE-92893/) |

The four rows cover four application versions across two application
numbers. Application `2720` is reused for different product generations.
Keep the order number and version together when selecting a file.

### Weinzierl

ETS manufacturer `M-00C5`.

| Family | Product | Order number | Application | Latest indexed version | Residential evidence | Official product download page |
| --- | --- | --- | --- | --- | --- | --- |
| IP interface | KNX IP Interface 731 | `5242` | `070E` | `11` | The 731 appears in separate Home Assistant installation and troubleshooting discussions. [Source](https://community.home-assistant.io/t/knx-looking-for-basic-step-by-step-guide/63503) | [Product downloads](https://weinzierl.de/de/produkte/knx-ip-interface-731/) |
| IP interface | KNX IP Interface 732 secure | `5248` | `0716` | `10` | Listed in a residential smart-home integration guide as a secure tunnelling interface. [Source](https://selorahomes.com/devices/weinzierl/knx-ip-interface-732-secure/) | [Product downloads](https://weinzierl.de/de/produkte/knx-ip-interface-732-secure/) |
| IP router | KNX IP Router 752 secure | `5249` | `0717` | `11` | Provides IP routing when a home has more than one KNX line. Home Assistant supports KNX routing. [Source](https://www.home-assistant.io/integrations/knx/) | [Product downloads](https://weinzierl.de/de/produkte/knx-ip-router-752-secure/) |
| Binary input | KNX IO 410.1 secure | `5513` | `040E` | `10` | Four local inputs support retrofitting conventional contacts onto the home bus. [Source](https://weinzierl.de/de/knx-io-ueberblick/) | [Product downloads](https://weinzierl.de/de/produkte/knx-io-410-1-secure/) |

For transport-only devices, record the application identity with an empty
reference subset. The IO device is a candidate for binary-input semantics.

## Keep on hold

Hager / Berker, Siemens, Zennio, Schneider Electric / Merten, Feller, Insta and
Basalte remain on hold. The [English and German permission drafts](vendor-permission-requests.md) ask about individual product files, local parsing
and publication of the limited fields. They have not been sent.

Other vendors and applications can enter through the same owned-device path
as evidence and a usable source become available.
