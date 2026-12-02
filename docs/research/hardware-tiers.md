# Hardware tiers for the six-IMU invisible keyboard

Public price and specification check, 2026-11-20. Prices are US dollars.

**Buy one wired Rev-A hand first:** six Adafruit LSM6DS3TR-C boards (#4503), one Adafruit TCA9548A (#2717), and one plain Seeed XIAO nRF52840 Plus (102010672). The active electronics cost **$77.64**. Allow **$227.59** for the build with a spare, harness, mounts, USB cable and delivery allowance. Borrow the exact DSLogic Plus or add **$149 once**, for **$376.59** before tax and other lab equipment. The first hand can answer whether six sensors deliver trustworthy, time-aligned tap data. A second admitted hand is needed for Core-28 calibration. [Assembly baseline](../implementation/rev-a-assembly-baseline.md) · [Capture contract](../implementation/gate0a-capture-stack.md) · [DSLogic Plus](https://www.dreamsourcelab.com/shop/logic-analyzer/dslogic-plus/)

The best value depends on the first measurement. The $11.95 LSM6DSOX improves accelerometer noise at ±4 g from 90 to 75 µg/√Hz for only $12 more per hand. It buys no extra acceleration range and requires a new sensor driver and capture contract. A narrow DSV16X board buys finger clearance. A DSV80X buys an independent impact waveform. Neither a lower noise floor nor a larger full scale has yet been shown to separate two keys on the same finger. Spend on those changes when worn data identify the limitation. [DS3TR-C datasheet](https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf) · [DSOX datasheet](https://www.st.com/resource/en/datasheet/lsm6dsox.pdf) · [Adafruit DSOX](https://www.adafruit.com/product/4438)

| Tier and question | Active electronics, 1 hand | Active electronics, 2 hands | Build budget, 1 hand | Build budget, 2 hands |
|---|---:|---:|---:|---:|
| Marketplace BMI270. Can a cheap sample lot produce usable raw data? | $32.20 est. | $64.40 est. | $91.90 est. | $183.80 est. |
| **Rev-A. Can the current acquisition and decoder design work?** | **$77.64** | **$143.40** | **$227.59** | **$386.32** |
| High-g lab rig. How much of a tap clips or falls between samples? | $109.28 | $218.56 | $231.66 | $463.32 |
| Wireless finger boards. Can a smaller mount preserve the signal over BLE? | $34.17 | $63.76 | $308.01 est. | $460.67 est. |

"Active electronics" counts six sensors, one controller and any bus switch per hand. In the wireless row the sensors are **loose ICs**. That subtotal cannot buy six working finger boards. Build budgets include one spare sensor per hand. They combine listed items and explicit allowances, before tax, customs, engineering time, lab instruments and participant costs. The two-hand column assumes one order. Buying the recommended hands in stages uses the 1-to-9 Adafruit price twice: **$155.28** active and **$400.18** budgeted for both, or **$549.18** with a shared analyzer. One combined order with the analyzer is **$535.32**. The project has yet to assemble a hand or pass a physical gate. [Roadmap cost assumptions](../implementation/first-prototype-roadmap.md#bill-of-materials) · [Project context](../../CONTEXT.md)

In the recorded-motion sweep, the Rev-A configuration recovered 2,033/3,162 keys with proximal finger boards and a dorsal reference. Moving the reference to the wrist cost 492 exact keys on the same presses, with all six held-out participants losing accuracy. Keep the reference on the dorsum even when the controller and bus switch sit at the wrist. The budget comparison to build is a qualified BMI270 lot at 200 Hz, on the middle phalanges with a proximal thumb and dorsal reference. It led the bus-feasible oracle comparison with 2,103/3,162 exact, with a paired difference of +2.2 percentage points [−3.2, +5.6] vs Rev-A. Across two sensor seeds and three fitting seeds, the BMI270 lead was +0.83 points [−1.96, +3.21]. With the same Rev-A sensor, the middle site led the six-seed test average at 67.1%, while proximal recovered 689 exact continuous key events against 577 at the middle site. Use the middle phalanges as the first alternative carrier position. The oracle scores assume known contact and finger and three calibration taps per slot. [Hardware design sweep](hardware-design-sweep.md)

## Parts and costs

Quantities are for one and two hands, respectively. Each budget uses the quoted seller and quantity break in its row. A listing establishes what a seller offered on the access date. Only a stated stock count establishes how many units the listing showed. An allowance estimates the cost of a specified build decision.

### Best quality per dollar for the first build

| Part | Qty, 1 / 2 | Unit or lot price | Why and source |
|---|---:|---:|---|
| XIAO nRF52840 Plus, plain, 102010672 | 1 / 2 | $10.99 | Native USB and the firmware's exact pin map. The California single-board listing showed $10.99, the family selector $10.40. Used the SKU price. Exact warehouse count unverified. [Seeed SKU](https://www.seeedstudio.com/Seeed-Studio-XIAO-nRF52840-Plus-p-6359.html) · [Family selector](https://www.seeedstudio.com/xiao-series-page/products/?cat=dev-boards) |
| TCA9548A, Adafruit 2717 | 1 / 2 | $6.95 | Selects one of six default-address branches. Listed in stock. [Adafruit](https://www.adafruit.com/product/2717) |
| LSM6DS3TR-C, Adafruit 4503 | 6+1 / 12+2 | $9.95 at 1–9, $8.96 at 10–99 | Six active and one replaceable spare per hand, direct INT1, documented PCB. Listed in stock. [Adafruit](https://www.adafruit.com/product/4503) · [DigiKey second source](https://www.digikey.com/en/products/detail/adafruit-industries-llc/4503/16637690) |
| Perma-Proto 1609, Molex SL harness and five Pololu wire spools | 1 / 2 sets | $75 / $100 total allowance | Six detachable five-wire branches per hand. Two builds share the spools. Borrow the specified crimp tool or quote a crimp service separately. [Exact connector, contact and wire BOM](../implementation/rev-a-assembly-baseline.md#exact-bill-of-materials) |
| Carriers, straps, insulation and strain relief | 1 / 2 sets | $25 / $50 total allowance | Holds the sensors rigidly against their carriers and shields skin from solder. [Mount drawing and materials](../implementation/rev-a-assembly-baseline.md#mechanical-placement) |
| Data USB cable(s), shared hub if needed | 1 / 2 paths | $15 / $25 total allowance | Raw frames and timing requests over native USB. [Roadmap BOM](../implementation/first-prototype-roadmap.md#bill-of-materials) |
| Delivery and rework | 1 / 2 hands | $25 per hand allowance | Destination and checkout charges unknown. [Roadmap BOM](../implementation/first-prototype-roadmap.md#bill-of-materials) |

At the two-hand break, 12 active boards cost $107.52 and two spares cost $17.92. Reuse one analyzer sequentially for the one-hand qualification runs. Two hands still need separate controllers and all twelve mounted sensors.

Bench access matters more than a $2 difference between IMUs. DigiKey listed the specified Molex 200218-7000 hand crimper at **$477.25**. Buying it and the analyzer would take the one-hand budget to **$853.84** before the scope, supplies and other equipment. The harness allowance already includes the board and wire: the Perma-Proto alone was $4.50 and the 70 ft red spool was $9.95. Ask a lab with the SL tooling to quote the 30 usable contacts per hand before deciding to buy it. [Molex crimper at DigiKey](https://www.digikey.com/en/products/detail/molex/2002187000/14311433) · [Perma-Proto](https://www.adafruit.com/product/1609) · [Pololu wire](https://www.pololu.com/product/2622)

### Ultra-cheap marketplace experiment

| Part | Qty, 1 / 2 | Unit price | Why and source |
|---|---:|---:|---|
| Generic BMI270 board with SPI, CS and INT exposed | 6+1 / 12+2 | $4.70 **estimate** | PriceArchive displayed $4.70 for a 1/5-piece AliExpress variant listing. The public seller page returned a CAPTCHA. Pack, PCB pinout, stock, seller provenance and unit price remain unverified. [AliExpress item](https://www.aliexpress.com/item/1005011678362449.html) · [Tracker](https://www.pricearchive.org/aliexpress.com/item/1005011678362449) |
| Raspberry Pi Pico, RP2040, plain | 1 / 2 | $4 starting price | Twenty-six GPIOs permit one shared SPI bus, six CS, six DRDY and two bench markers. [Raspberry Pi](https://www.raspberrypi.com/products/raspberry-pi-pico/) |
| Seven-conductor pigtails, connectors and fanout | 1 / 2 sets | $25 per hand allowance | Hand-soldered SPI branches. Quote after confirming the actual board pads. [Pico pinout](https://www.raspberrypi.com/products/raspberry-pi-pico/) |
| Removable carriers and straps, USB cable, delivery/rework | 1 / 2 sets | $15 + $5 + $10 per hand allowances | Fixture and cable for a separate bench prototype. Mount geometry depends on the received board. [Project mount reference](../implementation/rev-a-assembly-baseline.md#mechanical-placement) |

This is a conditional budget. It assumes seven individually usable boards at $4.70. A second seller listed a generic SPI BMI270 board at $7.64 before $12 displayed shipping. At that unit price the active electronics rise to $49.84 per hand and the budget to $112.48, before any delivery adjustment. An indexed AliExpress QMI8658A listing advertised $3.97, but other listings mix A, C, IC-only and populated-board variants. A QMI8658 board labelled “BMI160 compatible” requires its own register driver. Neither offer establishes the sensor on a delivered PCB. [Second BMI270 seller](https://www.ebay.com/itm/237067382026) · [QMI8658A listing, price unconfirmed](https://www.aliexpress.com/item/1005013087099914.html) · [Mixed QMI variants](https://www.aliexpress.com/item/1005004841071009.html)

### Premium lab rig for impact measurements

| Part | Qty, 1 / 2 | Unit price | Why and source |
|---|---:|---:|---|
| ST STEVAL-MKI247A, LSM6DSV80X DIL24 adapter | 6+1 / 12+2 | $17.38 | DigiKey showed 22 on hand. ST showed $17.21 at 1–2 and requested contact above that quantity. The adapter exposes CS, SDO, INT1, INT2 and both supply pins. [DigiKey](https://www.digikey.com/en/products/detail/stmicroelectronics/STEVAL-MKI247A/26419488) · [ST store](https://estore.st.com/en/steval-mki247a-cpn.html) · [Schematic](https://www.st.com/resource/en/schematic_pack/steval-mki247a-schematic.pdf) |
| Raspberry Pi Pico 2, RP2350, plain | 1 / 2 | $5 starting price | Native USB and sufficient exposed pins for SPI and direct interrupts. The lab can probe every branch. [Raspberry Pi](https://www.raspberrypi.com/products/raspberry-pi-pico-2/) |
| DIL carriers, seven-wire branches, keyed fanout and probe points | 1 / 2 sets | $55 per hand allowance | Fit the adapter to a test fixture. Supply VDD and VDDIO at the designed voltage. [ST board brief](https://www.st.com/resource/en/data_brief/steval-mki247a.pdf) |
| Rigid carriers and straps, USB cable, delivery/rework | 1 / 2 sets | $25 + $10 + $15 per hand allowances | Measure adapter motion before using it in a worn comparison. [Project mount reference](../implementation/rev-a-assembly-baseline.md#mechanical-placement) |

Start the comparison with **one $17.38 adapter** beside a Rev-A sensor on a rigid tap fixture. Record the reference contact time, raw low-g and high-g streams, clipping fraction, and peak attenuation after filtering to 200 Hz. Compare ±4 g against ±16 g on the existing chip before attributing a clipped ±4 g trace to a hardware limit. The lab budget scales to six identical adapters if the paired experiment warrants it. A slower output can miss a brief impact even when every sampled value fits inside the range. The DIL24 board is a measurement fixture with exposed pins. Its mass and carrier can change the tap itself. [ST DSV80X, §§3–6](https://www.st.com/resource/en/datasheet/lsm6dsv80x.pdf) · [Rev-A measurement ranges](../implementation/first-prototype-roadmap.md#firmware-implementation-plan)

### Future wireless wearable

| Part | Qty, 1 / 2 | Unit or lot price | Why and source |
|---|---:|---:|---|
| LSM6DSV16XTR, LCSC C5267406, loose LGA | 6+1 / 12+2 | $2.8867 at 1+, $2.505 at 10+ | Six identical small sensor boards per hand, one spare IC. LCSC showed 18,688 chips. Include assembly below. [LCSC](https://www.lcsc.com/product-detail/C5267406.html) |
| XIAO nRF54L15 plain, 101991421 | 1 / 2 | $9.90 | One BLE radio and acquisition clock per hand. SKU price verified, warehouse count unverified. [Seeed](https://www.seeedstudio.com/XIAO-nRF54L15-p-6493.html) |
| Adafruit TCA9548A, 2717 | 1 / 2 | $6.95 | Keep the eight-way switch on the wrist for this prototype. Route six separate DRDY lines from the finger/dorsal boards. [Adafruit](https://www.adafruit.com/product/2717) |
| Protected 350 mAh LiPo, Adafruit 4237 | 1 / 2 | $5.95 | Wrist cell, with clearance for the pouch. Match cell polarity, protection and allowed charge current to the board before use. [Adafruit](https://www.adafruit.com/product/4237) · [Seeed power design](https://wiki.seeedstudio.com/xiao_nrf54l15_sense_getting_started/) |
| Panel setup and stencil | 1 shared lot | $150 allowance | One panel design shared across both hands, with a signed axis map for each mount. Fabricator quote pending. [Flex capabilities](https://jlcpcb.com/capabilities/flex-pcb-capabilities) |
| Assembled sensor islands, passives, flex tails, connectors and wrist fanout | 1 / 2 sets | $55 per hand allowance | Small rigid sensor PCBs plus separate flexible tails. Quote stack-up, LGA assembly, minimum lot, yield and spare board assembly. [Flex capabilities](https://jlcpcb.com/capabilities/flex-pcb-capabilities) |
| Straps and wrist enclosure, cell connector/switch, commissioning cable, delivery/rework | 1 / 2 sets | $25 + $10 + $10 + $15 per hand allowances | Keep battery and connector bulk off the fingers. [Cell mechanical details](https://www.adafruit.com/product/4237) |

The panel and assembly allowances are sensitivity inputs. Each additional $100 of setup adds $100 to either build, and a failed panel can require a second setup. PCB design labor, a central BLE adapter if the test host needs one, and radio/thermal qualification are additional costs. For a no-layout fit trial use one SparkFun Micro DSV16X (SEN-21336), **19.05 × 7.62 mm**, $25.50 on the inspected storefront, in stock. This uses about 68% less board area than the 25.3 × 17.8 mm Adafruit board. The connector, cable exit, and carrier still determine the width on the finger. SparkFun documents one interrupt on the Micro and two on its larger board. Verify the actual Micro pin against the proposed timing mode. [SparkFun Micro](https://www.sparkfun.com/sparkfun-micro-6dof-imu-breakout-lsm6dsv16x-qwiic.html) · [Board-specific pinouts](https://docs.sparkfun.com/SparkFun_6DoF_LSM6DSV16X/single_page/)

## Which IMU earns its place?

Noise figures below are typical amplitude densities per axis. A is in µg/√Hz, G in millidegrees/s/√Hz. Current is for one IC in the stated operating mode. Board LEDs, regulators, pull-ups, radio, cell conversion loss and cabling add to it. Listed rates are output data rates (ODRs). The analog bandwidth, digital filter delay and FIFO drain time also affect a tap recording. These parts have roughly 2.5 × 3 mm package footprints. The populated board, connector and strain relief usually set the size on the finger.

| IMU | A / G noise | Timing, FIFO and range | Typical current | Board or purchasing consequence |
|---|---|---|---|---|
| LSM6DS3TR-C | 90 at ±2/4/8 g, 130 at ±16 g / 5 | 208 Hz available, up to 6.66 kHz. 4 KB FIFO, 24-bit sensor timestamp. ±16 g, ±2000 dps maximum. Rev-A uses pulsed XL DRDY and direct registers. | 0.90 mA combo HP at 1.6 kHz | #4503 weighs 1.7 g before wiring. Pimoroni also lists the Adafruit board, local price and quantity unverified. Seeed's $12.90 in-stock Grove 105020012 is advertised as LSM6DS3, a different part designation. [ST, Tables 3–4](https://www.st.com/resource/en/datasheet/lsm6ds3tr-c.pdf) · [Pimoroni](https://shop.pimoroni.com/products/adafruit-lsm6ds3tr-c-6-dof-accel-gyro-imu-stemma-qt-qwiic) · [Seeed](https://www.seeedstudio.com/Grove-6-Axis-Accelerometer-Gyroscope.html) |
| LSM6DSO / DSOX | 70/75/80/110 at ±2/4/8/16 g / 3.8 | 208 Hz available, up to 6.66 kHz. Tagged timestamp FIFO, 3 KB physical, up to 9 KB compressed. ±16 g, ±2000 dps. DSOX adds a machine-learning core. | 0.55 mA combo HP | Adafruit DSOX $11.95. Pololu DSO #2798 is 22.86 × 12.7 mm, $19.95 single or $18.35 at 5+. Both expose interrupts. [DSO](https://www.st.com/resource/en/datasheet/lsm6dso.pdf) · [DSOX](https://www.st.com/resource/en/datasheet/lsm6dsox.pdf) · [Adafruit](https://www.adafruit.com/product/4438) · [Pololu](https://www.pololu.com/product/2798) |
| LSM6DSV16X | 60 across ±2–16 g / 2.8 | Nominal HP family includes 120/240/480/960 Hz up to 7.68 kHz. ±4000 dps. Tagged timestamps, 1.5 KB FIFO or up to 4.5 KB compressed. Embedded low-power sensor fusion (SFLP) can output a game rotation vector. | 0.65 mA combo HP | Small SparkFun Micro for fit trials, LCSC IC for a custom board. SFLP can be compared offline against the six raw axes. It does not supply contact labels or absolute position. [ST, Tables 3–4 and §6.12](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf) · [SparkFun](https://www.sparkfun.com/sparkfun-micro-6dof-imu-breakout-lsm6dsv16x-qwiic.html) |
| LSM6DSV80X | 60 low-g, 1000 high-g / 3.8 | Independent ±32/64/80 g acceleration alongside ±2/4/8/16 g. High-g starts at 480 Hz and reaches 7.68 kHz. Gyro ±250 through ±4000 dps. Tagged FIFO, 1.5 KB physical, up to 4.5 KB compressed, SFLP. | 0.670 mA gyro + low-g HP, 0.8 mA combo including high-g | Prefer the simultaneous low/high-g channels for investigating impact. High-g requires the compatible low-g operating mode. ST's adapter exposes the needed signals. [ST, Tables 3–4, 19 and 137](https://www.st.com/resource/en/datasheet/lsm6dsv80x.pdf) · [Adapter](https://www.st.com/en/evaluation-tools/steval-mki247a.html) |
| ICM-42688-P | 65 X/Y, 70 Z at 10 Hz / 2.8 | 200 Hz available, up to 32 kHz, ±16 g, ±2000 dps. 2 KB FIFO with timestamp, FSYNC and external clock options. Check how the board routes the multiplexed pin. | 0.88 mA six-axis low noise | Attractive for a shared-clock timing experiment. MikroE 6DOF IMU 14 Click listed $30 single, out of stock. An eval board or custom PCB still needs a mount. [TDK DS-000347](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000347-icm-42688-p-v1.6.pdf) · [MikroE](https://www.mikroe.com/6dof-imu-14-click) |
| ICM-45686 | 70 through ±8 g, 80 at ±16 g, 110 at ±32 g at 10 Hz / 3.8 | 200 Hz available, up to 6.4 kHz. Up to 8 KB FIFO with timestamps. External clock support, ±32 g, ±4000 dps. | 0.42 mA six-axis low noise at 1600 Hz | Better range and current than 42688-P, higher quoted gyro noise. EV_ICM-45686 listed at $34.61 in distributor search, exact on-hand count unverified. Consider this for a custom ring if ±16 g clips and 32 g is enough. [TDK DS-000577](https://invensense.tdk.com/wp-content/uploads/documentation/DS-000577_ICM-45686.pdf) · [DigiKey EV board](https://www.digikey.com/en/products/detail/tdk-invensense/EV-ICM-45686/24883422) |
| BMI270 | 160 at ±8 g normal / 7 performance | 200/400 Hz available. Up to 1.6 kHz A, 6.4 kHz G via FIFO. 2 KB standard FIFO, 24-bit sensor time, 39.0625 µs ticks. ±16 g, ±2000 dps. | 0.685 mA at full ODR | The marketplace board needs a Bosch initialization image, lot checks and a measured pinout. SparkFun Micro SEN-22398 listed $15.50 in stock as a documented I²C alternative. [Bosch, §§4.6–4.7](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi270-ds000.pdf) · [Bosch parameters](https://www.bosch-sensortec.com/en/products/motion-sensors/imus/bmi270) · [SparkFun](https://www.sparkfun.com/sparkfun-micro-6dof-imu-breakout-bmi270-qwiic.html) |
| BMI323 | 180 at ±8 g HP / 7 | 200/400 Hz available, up to 6.4 kHz. 2 KB FIFO with timestamps. ±16 g, ±2000 dps. Hardware sync of A/G within one IC. | 0.790 mA per Bosch product page | Bosch Shuttle Board 3.0 BMI323 listed at $16.20 through distribution. A straightforward lab alternative with higher accelerometer noise than the ST options. [Bosch datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi323-ds000.pdf) · [Bosch parameters](https://www.bosch-sensortec.com/en/products/motion-sensors/imus/bmi323) · [DigiKey](https://www.digikey.com/en/products/detail/bosch-sensortec/SHUTTLE-BOARD-3-0-BMI323/16719592) |
| BHI360 | 160 at ±8 g normal / 7 at ±250 dps performance | ±16 g, ±2000 dps. Virtual sensor stack up to 800 Hz, timestamped FIFO events and configurable report latency. Verify the actual virtual sensor rate after requesting it. | 0.689 mA normal or 0.974 mA performance at max ODR with Fuser2 asleep. Fusion adds workload. | Bosch BHI360 Shuttle Board 3.0 listed at $16.20 through distribution. Six hubs would add firmware loading and timing reconstruction; the project already decodes locally on the host. [Bosch datasheet, §§5, 13, 14](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bhi360-ds000.pdf) · [DigiKey](https://www.digikey.com/en/products/detail/bosch-sensortec/SHUTTLE-BOARD-3-0-BHI360/19522586) |

Bosch's newer BMI560 is worth checking before a production layout. Bosch quotes <50 µg/√Hz at ≤8 g and <3 mdps/√Hz. Its product page directs sample inquiries to sales and describes high-volume production as planned. A small-quantity stocked breakout and price could not be verified. The lab can already test low-noise and extended-range hypotheses with the parts above. [Bosch BMI560](https://www.bosch-sensortec.com/en/products/motion-sensors/imus/bmi560)

## Bus, cables and mounts

| Topology | Pins at the controller, including two timing markers | Consequence for this hand |
|---|---:|---|
| Rev-A 400 kHz I²C plus TCA9548A | 2 bus + 6 DRDY + 2 markers = 10 | One five-conductor branch per sensor. The mux handles duplicate addresses and disconnects unused branch capacitance. The minimum observed transaction shape to look for is 207 clocks/read. At 6 × 208 Hz this costs 64.584% of bus clocks before delays. Four status polls on every read would exceed one conversion period in a six-way collision. [Timing budget](../implementation/first-prototype-roadmap.md#static-timing-and-bandwidth-budget) · [TI switch](https://www.ti.com/product/TCA9548A) |
| Shared 4-wire SPI with separate chip selects | 3 bus + 6 CS + 6 DRDY + 2 markers = 17 | Seven conductors per sensor including power and return. Avoids address selection. At an illustrative 4 MHz, a command plus 12 data bytes takes 26 µs on the wire, before CS, status and scheduling. Keep stubs short, verify deselected MISO is high impedance, and scope edges on the assembled harness. Pico/Pico 2 expose enough pins. [Pico pinout](https://www.raspberrypi.com/products/raspberry-pi-pico/) · [ST adapter signals](https://www.st.com/resource/en/schematic_pack/steval-mki247a-schematic.pdf) |
| MCU beside each IMU | Depends on the uplink | Shortens the local sensor bus. Adds six processors, firmware images or addressed instances, power budgets and clock mappings per hand. A wired uplink still needs a return path and arbitration. Per-finger radios add cells or power wires and twelve links for a pair. Reconsider only if cable motion or signal integrity survives a measured harness redesign. |

A four-pin Qwiic/STEMMA QT lead carries power, ground, SDA and SCL. DRDY requires a fifth conductor. A bare five-position 1 mm JST-SH assembly is a packaging candidate for a new board. It needs its own mating header, cavity map and anchor. The Rev-A sensor ends use five individually soldered pads and the forearm fanout uses five-position Molex SL. The frozen branches are 105–150 mm long. Measure pull-ups and rise time with exactly one branch selected. Six parallel pull-ups, a line left floating on a selected branch, or a level shifter with a driven MISO can each invalidate an otherwise plausible schematic. [Assembly and wire lengths](../implementation/rev-a-assembly-baseline.md#frozen-connector-and-wire-contract) · [JST SH drawings](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf) · [Qwiic wiring](https://www.sparkfun.com/qwiic)

Mount the five sensors on the proximal phalanges, plus one rigidly indexed dorsal reference. Start with the specified rigid carriers, thin skin-side insulation, adjustable hook-and-loop and dorsal service loops. An open, keyed ring with a flat board seat is a reasonable next mechanical trial. A silicone thimble adds friction and damping, and fingertip placement changes the lever arm. Moving the sensor distally changes the experiment. Compare cable tug, rotation, axis map, mass and repeatability after removal and refitting. Keep solder joints and stiffener ends out of the joint bend. The 35 × 25 mm Rev-A finger carrier is deliberately larger than a finished ring. [Mount geometry and qualification](../implementation/rev-a-assembly-baseline.md#mechanical-placement)

## Controller and wireless timing

| Controller | Public board price | Decision |
|---|---:|---|
| XIAO nRF52840, Plus, Sense | $9.90 plain, $10.99 exact Plus listing, $15.90 Sense | Native USB and BLE on one MCU. The chosen Plus uses standard edge pins for Rev-A and has additional rear pads. A built-in Sense IMU at the forearm would measure a different body segment through a different bus path. [Seeed board comparison](https://www.seeedstudio.com/Seeed-Studio-XIAO-nRF52840-Plus-p-6359.html) · [Family prices](https://www.seeedstudio.com/xiao-series-page/products/?cat=dev-boards) |
| XIAO nRF54L15 plain | $9.90 | 128 MHz Cortex-M33, 1.5 MB NVM and 16 advertised GPIO. Good BLE prototype after USB evidence. Onboard SAMD11 supplies the debug/serial USB path. Port the capture firmware and test interrupt routing, sustained transport and the debugger's power draw. [Seeed pinout](https://wiki.seeedstudio.com/xiao_nrf54l15_sense_getting_started/) · [Zephyr board documentation](https://docs.zephyrproject.org/latest/boards/seeed/xiao_nrf54l15/doc/index.html) |
| XIAO ESP32-C3 / C6 / S3 | $4.90 / $5.20 / $7.49 | Low-cost BLE with Wi-Fi. C3/C6 provide fixed-function USB Serial/JTAG. S3 also has programmable USB OTG and more compute. A new firmware target, radio scheduling, USB behavior and battery measurements would be needed for all three. Wi-Fi adds no required function to this keyboard. [Board selector](https://www.seeedstudio.com/xiao-series-page/products/?cat=dev-boards) · [C3 USB](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-guides/usb-serial-jtag-console.html) · [C6 USB](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c6/api-guides/usb-serial-jtag-console.html) · [S3 USB](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/usb_device.html) |
| XIAO RP2040 / RP2350, Pico / Pico 2 | $3.90 / $4.90 XIAO, from $4 / $5 Pico | Native USB, programmable I/O for edge capture, no radio on these plain boards. A compact XIAO is attractive for mux wiring. A Pico's 26 exposed GPIOs simplify the lab's 17-signal SPI arrangement. The board belongs at the wrist/bench. [Seeed selector](https://www.seeedstudio.com/xiao-series-page/products/?cat=dev-boards) · [Pico](https://www.raspberrypi.com/products/raspberry-pi-pico/) · [Pico 2](https://www.raspberrypi.com/products/raspberry-pi-pico-2/) |

The maximum framed stream is 162 bytes × 200/s = **32,400 B/s or 259.2 kbit/s per hand**, 518.4 kbit/s for both before wireless overhead. At a 7.5 ms connection interval, 1.5 frames arrive per hand per interval on average. One notification per interval cannot carry one complete frame per sample without batching or more notifications. A 247-byte ATT MTU has 244 payload bytes, enough for one maximum frame. Request a 2M PHY, data length extension and multiple packets per event, then record what the central actually negotiates on **both** links. Nordic's high-throughput figures depend on MTU, event length, PHY and traffic direction. They are single-link benchmarks. [Wire budget](../implementation/first-prototype-roadmap.md#usb-stream) · [Nordic GATT measurements](https://docs.nordicsemi.com/r/bundle/sds_s140/page/sds/s1xx/ble_data_throughput/ble_data_throughput.html)

Timestamp each source edge at the hand. Retain its offset from the aggregate, sequence number and reset epoch across BLE. Fit offset and drift separately for each hand against host monotonic time. Test both radios streaming with retries, queueing and reconnects. BLE notifications arrive in bursts; the existing USB receipt-time fit may fail the **2 ms p95 controller-to-host residual**. Compare the two mapped clocks to a common physical timing pulse on both controllers. A radio-anchor or timestamped request/reply design needs a new timing contract if receipt jitter exceeds the limit. Report residuals, inter-hand error, lost frames and end-to-end latency separately. For power, log current over a complete two-link typing/idle run with the debugger detached. Six DSV16Xs alone draw about 3.9 mA at their quoted combo HP operating point. A 350 mAh rating without the measured total load cannot establish runtime. [Architecture timing and boundaries](../implementation/reference-architecture.md#independent-hardware-architecture) · [ST electrical specifications](https://www.st.com/resource/en/datasheet/lsm6dsv16x.pdf)

## Gate 0A instruments and power

| Option | Public price | Where it fits |
|---|---:|---|
| DreamSourceLab DSLogic Plus | $149 sale, $199 list, in stock | Buy or borrow this exact model for canonical evidence. Six INT1, D8, D9, SDA and SCL require ten simultaneous channels. The project requires a 20 MHz preflight and 2 MHz sustained capture. [DreamSourceLab](https://www.dreamsourcelab.com/shop/logic-analyzer/dslogic-plus/) · [Pinned driver, firmware and trace](../implementation/gate0a-capture-stack.md) |
| FX2-class eight-channel USB analyzer | $19.99 example | Enough for a single sensor or bus debug. Two independent eight-channel captures cannot establish the project's common-sample D8/D9 and six-IRQ ordering. [Retailer specifications](https://lonelybinary.com/en-us/collections/tools/products/logic-analyzer-kit-8-channel-24mhz-usb) |
| Kingst LA1010 / LA2016, 16 channels | $68 / $138 | Practical bench alternatives. Either requires its own evidence for lossless hour-long streaming, raw layout and overflow detection before changing the gate. [Kingst](https://www.qdkingst.com/en/products) |
| DSLogic U3Pro16, 16 channels | $299 | Useful for faster lab SPI. The Rev-A wrapper pins the Plus firmware and driver. Capturing every lab SPI, select, IRQ and marker at once would require 17 inputs, even on the faster model. [DreamSourceLab](https://www.dreamsourcelab.com/shop/logic-analyzer/dslogic-u3pro16/) |

The decisive Plus run is **7,220,000,000 little-endian 16-bit words**, 14,440,000,000 bytes over 3,610 s. The patched stack detects transport faults and uses counters wide enough for the run. Peak advertised MS/s and a screenshot do not establish either property. Reuse a single instrument for separate hands. A two-hand synchronization experiment needs an independent common event visible on both hand clocks. [Capture and scoring contract](../implementation/gate0a-capture-stack.md#why-2-mhz-and-7220000000-samples)

Budget separately for two independently current-limited bench outputs, a DMM, a differential shunt measurement or current probe, contact temperature probes and an analog scope (at least 1 MHz measurement bandwidth and 10 MS/s per the baseline). Rev-A requires a USB data/power breakout with **host VBUS physically disconnected**, data and ground passed through, and a qualified 5 V/80 mA bench feed. Leave the power link open through split-rail measurements. An ordinary powered hub or inline USB power meter cannot enforce those limits. A galvanic USB isolator is optional for a separately characterized ground path. A classic ADuM3160 tops out at 12 Mbit/s, below even the analyzer's 32 Mbit/s raw payload. Probe grounds and a second USB cable can bridge an isolation barrier. Obtain lab-equipment prices after checking inventory. [Gate B power procedure](../implementation/rev-a-assembly-baseline.md#gate-b-current-limited-bench-power) · [Analog Devices ADuM3160](https://www.analog.com/media/en/technical-documentation/data-sheets/ADuM3160.pdf)

## Marketplace acceptance and revision decisions

Screen sellers by exact IC suffix, board revision, actual PCB photos of both sides, dimensions, schematic, signal names, and reorderable listing. Ask for the part source and lot information. Look for recent buyer photos of the selected variant, consistent silkscreen and visible interrupt pads. Trackers, reviews and WHO_AM_I alone cannot authenticate silicon. For example, the second BMI270 listing's $5.28 “Standard” figure was delivery, not a sensor price. [Second listing](https://www.aliexpress.com/item/1005011974187384.html)

Qualify one sample before valuing a batch. Compare package markings with the manufacturer drawing, meter the straps, pull-ups, rails and interrupt pad, read chip ID and configuration back, and exercise the documented self-test. Capture stationary noise at known ODR/range/filter and six gravity orientations. Count DRDY edges, measure their interval distribution, check coherent bursts or tagged FIFO samples, test saturation and inspect power. Repeat identity, orientation, timing and noise checks for every installed board. Reject a silent substitution, a board that powers the bus through an unpowered rail, an inaccessible interrupt, unexpected CS behavior or inconsistent parts within the lot. A seller with a repeatable board revision and accessible signals is worth more here than a small unit discount. [Bosch BMI270 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi270-ds000.pdf) · [Project acceptance gates](../implementation/rev-a-assembly-baseline.md)

**Decision for the current spec:** build Rev-A as drawn. The November prices update the estimate. The recommended hardware needs no specification change. First record clipping, missing or late reads, sample age and mechanical movement at ±4 g, ±1000 dps. If bus service is the failure, move the same IMU to SPI before changing the sensing element. If motion clips, characterize higher full scale and sampling rate on a bench fixture, then compare the DSV80X. If board width or cable torque spoils remounts, compare the DSV16X Micro or custom sensor island before paying for a radio.

Each alternative above is a proposed new revision. Freeze register identities and configuration, bus and IRQ map, source timestamp meaning, scale, filter/group delay, aggregate selection and trace decoder for that revision. A FIFO watermark timestamps a batch becoming ready. Reconstruct individual sample times and measure loss before treating FIFO reads as sample evidence. For the lab comparison a candidate setting is 240 Hz low-g/gyro and 960 Hz high-g, with the additional raw stream retained separately for the experiment. For wireless, try 240 Hz raw into the 200 Hz output with a measured FIFO-drain budget. At the new rate the Rev-A 207-clock transaction shape would already consume 74.52% at 400 kHz. Keep raw six-axis samples for local decoding, measure remount repeatability and repeat timing, electrical and held-out gates before comparing Core-28 results. [Current acquisition contract](../implementation/reference-architecture.md#independent-hardware-architecture) · [FIFO and decimation audit](source-integrity-audit.md) · [Physical study protocol](../implementation/physical-study-protocol.md)

## Simulator IMU profiles

The JSON below describes the specified silicon. It supplies nominal ODR options for the stated modes, positive magnitudes of symmetric full-scale ranges, and typical white-noise densities. To simulate filtered white noise, multiply density by the square root of the filter's equivalent noise bandwidth in Hz. Apply per-axis bias, mount rotation, drift, filter delay, ADC limits and independent starting phase separately. Timestamp resolution, ODR error and sample-to-sample jitter describe different quantities. A null jitter means no measured distribution is available. Only the Rev-A operating point is frozen. The project simulator has no implied loader for this research schema.

```json
{
  "schema_version": 1,
  "as_of": "2026-12-01",
  "tiers": {
    "marketplace": {
      "imu": "BMI270",
      "odr_mode": "Normal/performance options. Gyro 6400 Hz requires FIFO.",
      "accel_odr_hz": [12.5, 25, 50, 100, 200, 400, 800, 1600],
      "gyro_odr_hz": [25, 50, 100, 200, 400, 800, 1600, 3200, 6400],
      "candidate_raw_odr_hz": 200,
      "accel_full_scale_g": [2, 4, 8, 16],
      "gyro_full_scale_dps": [125, 250, 500, 1000, 2000],
      "accel_noise_ug_per_sqrt_hz": 160,
      "gyro_noise_mdps_per_sqrt_hz": 7,
      "noise_conditions": "Accel normal at 8 g and 25 C. Gyro performance mode.",
      "sample_jitter_rms_us": null,
      "timing_notes": "39.0625 us sensor-time tick. Fit each clock and measure DRDY on the accepted lot."
    },
    "recommended_rev_a": {
      "imu": "LSM6DS3TR-C",
      "odr_mode": "High-performance accel and gyro.",
      "accel_odr_hz": [12.5, 26, 52, 104, 208, 416, 833, 1666, 3332, 6664],
      "gyro_odr_hz": [12.5, 26, 52, 104, 208, 416, 833, 1666, 3332, 6664],
      "raw_odr_hz": 208,
      "aggregate_odr_hz": 200,
      "accel_full_scale_g": [2, 4, 8, 16],
      "gyro_full_scale_dps": [125, 250, 500, 1000, 2000],
      "selected_accel_g": 4,
      "selected_gyro_dps": 1000,
      "accel_noise_ug_per_sqrt_hz": 90,
      "accel_noise_ug_per_sqrt_hz_at_16g": 130,
      "gyro_noise_mdps_per_sqrt_hz": 5,
      "noise_conditions": "High performance. Accel 90 at 2, 4 or 8 g.",
      "sample_jitter_rms_us": null,
      "timing_notes": "Six independent oscillators. Stamp pulsed accel INT1, select latest committed read on the 200 Hz grid. Gyro conversion phase relative to accel is unmeasured."
    },
    "high_g_lab": {
      "imu": "LSM6DSV80X",
      "odr_mode": "Nominal high-performance low-g accel and gyro, independent high-g channel.",
      "accel_odr_hz": [7.5, 15, 30, 60, 120, 240, 480, 960, 1920, 3840, 7680],
      "gyro_odr_hz": [7.5, 15, 30, 60, 120, 240, 480, 960, 1920, 3840, 7680],
      "candidate_raw_odr_hz": 240,
      "accel_full_scale_g": [2, 4, 8, 16],
      "gyro_full_scale_dps": [250, 500, 1000, 2000, 4000],
      "accel_noise_ug_per_sqrt_hz": 60,
      "gyro_noise_mdps_per_sqrt_hz": 3.8,
      "high_g_odr_hz": [480, 960, 1920, 3840, 7680],
      "candidate_high_g_odr_hz": 960,
      "high_g_full_scale_g": [32, 64, 80],
      "high_g_noise_ug_per_sqrt_hz": 1000,
      "noise_conditions": "High performance, separate low-g and high-g outputs.",
      "sample_jitter_rms_us": null,
      "timing_notes": "Reconstruct both acceleration streams from their own ODR and FIFO tags. Calibrate their phase and delay against the bench reference."
    },
    "future_wireless": {
      "imu": "LSM6DSV16X",
      "odr_mode": "Nominal high-performance accel and gyro.",
      "accel_odr_hz": [7.5, 15, 30, 60, 120, 240, 480, 960, 1920, 3840, 7680],
      "gyro_odr_hz": [7.5, 15, 30, 60, 120, 240, 480, 960, 1920, 3840, 7680],
      "candidate_raw_odr_hz": 240,
      "candidate_aggregate_odr_hz": 200,
      "accel_full_scale_g": [2, 4, 8, 16],
      "gyro_full_scale_dps": [125, 250, 500, 1000, 2000, 4000],
      "accel_noise_ug_per_sqrt_hz": 60,
      "gyro_noise_mdps_per_sqrt_hz": 2.8,
      "noise_conditions": "High performance, all low-g accel ranges.",
      "sample_jitter_rms_us": null,
      "timing_notes": "Model six local sample phases and two hand-to-host clock fits. Add BLE scheduling and retransmission delay after acquisition."
    }
  }
}
```
