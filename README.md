# Alfen

Home Assistant integration for Alfen EV charging stations on the NG9xx
platform (Eve Single, Eve Double and Eve Single Pro-line) over Modbus TCP,
built on [alfen-modbus](https://github.com/darkrain-nl/alfen-modbus). The
station is read and controlled directly over your local network, with no
cloud account or backoffice involved.

## Use cases

- Put EV charging on the [Energy dashboard](https://www.home-assistant.io/docs/energy/):
  add each socket's energy sensor as an individual device, measured by
  the station's own meter.
- Know what the car is doing: the Mode 3 state shows whether a car is
  plugged in, charging or done, so you can be notified when charging
  stops or a plugged-in car doesn't start.
- Charge on solar surplus or a cheap tariff: set the socket's max current
  or switch between one and three phases from an automation.

## Requirements

- Home Assistant 2026.12 or newer.
- A wired Ethernet connection from the station to the network Home
  Assistant is on.
- The **Active Load Balancing** license. This is a paid feature: Alfen
  issues a license key for your station. Without it the station offers no
  Modbus TCP at all, even for reading.
- The station accepts two Modbus TCP connections at once. The
  integration shares one connection through Home Assistant's Modbus
  connection, so it takes a single slot; if two other systems already
  read the station, stop one first.

### Charging station settings

Make these in Alfen's ACE Service Installer (you can request an account
from Alfen):

| Setting | Value | Needed for |
| :--- | :--- | :--- |
| License key | Contains the Active Load Balancing license | Everything |
| Active Load Balancing | On | Everything |
| Data Source | Energy Management System | Everything |
| Protocol Selection | Modbus TCP/IP | Everything |
| Allow single-/multiphase charging | On | Charging phases |
| Mode (TCP/IP EMS) | Socket, or SCN for a Smart Charging Network | Max current numbers |
| Validity time (TCP/IP EMS) | Leave at 60 s, or keep it well over 20 s | Max current numbers |

Firmware 7.4.6 has no separate settings to allow reading or writing: with
Energy Management System as the data source, the station answers reads
and accepts max currents. Alfen's register guide and older firmware also
name **Allow reading**, **Allow writing maximum currents**, **Enable
sockets** and **Enable Smart Charging Network**; turn those on if your
station has them.

With Energy Management System as the data source, the station charges at
its safe current whenever no max current is held, for example while
Home Assistant is not running.

Without a Smart Charging Network license the station sets Mode to Socket
itself.

<!-- ha-marketplace:exclude-start -->
## Installation

Install Alfen from the Home Assistant Marketplace:

1. [Open Alfen in your Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=darkrain-nl&repository=alfen&category=integration).
   Alfen is not in the Marketplace catalog yet, so this adds it as a
   custom repository, which needs GitHub connected to the Marketplace.
2. Select **Install**.
3. Set it up from the step the Marketplace offers, or add the
   integration from **Settings > Devices & services**.

An update takes effect after a restart; Home Assistant asks for one
under **Settings > Repairs**.

Manual install: copy `custom_components/alfen` into your configuration
directory's `custom_components` folder and restart.
<!-- ha-marketplace:exclude-end -->

## Configuration

| Field | Description |
| :--- | :--- |
| Host | The hostname or IP address of your Alfen charging station. |

Each station is identified by its serial number, so it can only be added
once. Home Assistant also discovers Alfen stations on your network
through mDNS, but only once a station answers over Modbus, so make the
station settings first.

To change the host later, choose **Reconfigure** on the integration
entry. It only accepts the same station, checked by its serial number.

## Entities

The integration adds one device for the station, with its manufacturer,
model, firmware version and serial number. Each socket gets its own set
of entities; a station with two sockets, such as the Eve Double, has a
set for **Socket 1** and a set for **Socket 2**.

### Sensors

- **Socket 1 power**: the power the socket is delivering now.
- **Socket 1 energy**: the total energy the socket has delivered, in kWh.
  This counter only increases.
- **Socket 1 Mode 3 state**: the charging state, as defined by IEC 61851.
- **Socket 1 current L1/L2/L3**: the current the car draws on each
  phase.
- **Socket 1 applied max current**: the max current the station applies
  now, with all its limits taken together.

Diagnostic sensors:

- **Socket 1 safe current**: what the station charges with when no max
  current is held, as set in ACE Service Installer.
- **Socket 1 voltage L1/L2/L3**: the voltage on each phase. Disabled by
  default.
- **Board temperature**: the temperature of the station's board, not of
  its surroundings.
- **Active max current**: the most current the whole station may draw
  now.

### Binary sensors

Both are diagnostic:

- **Backoffice connection**: whether the station is connected to an OCPP
  backoffice, such as a charge point operator or a platform for
  emission reduction units (ERE).
- **Socket 1 operative**: whether the socket is available for charging.

In automations, use the state value rather than the name shown in the UI:

| Value | Shown as |
| :--- | :--- |
| `a` | No vehicle |
| `b1` | Vehicle connected |
| `b2` | Vehicle connected, ready |
| `c1` | Vehicle waiting to charge |
| `c2` | Charging |
| `d1` | Vehicle waiting to charge with ventilation |
| `d2` | Charging with ventilation |
| `e` | No power |
| `f` | Error |

### Controls

- **Socket 1 max current** (number): the most current the socket may
  charge with, 0 to 32 A. Use 0 A to pause charging; anything else must
  be at least 6 A.
- **Socket 1 charging phases** (select): charge on 1 phase or 3 phases.
- **Smart Charging Network L1/L2/L3 max current** (number): only when the
  station is part of a Smart Charging Network. Each phase is set on its
  own.

The station only keeps a written max current for its validity time, then
falls back to its safe current. Home Assistant keeps a value you set in
force by sending it again before it runs out, about every 40 s with the
default 60 s validity time. Keep in mind:

- The value lives in memory. After a Home Assistant restart the station
  falls back to its safe current until something sets the value again,
  so give automations that set it a Home Assistant start trigger too.
- If another system writes a different max current over Modbus, Home
  Assistant steps back, stops resending its own value and logs a warning.
- If a write fails, Home Assistant sends it again on the next poll.

If one socket does not answer, only that socket's entities become
unavailable; the other socket keeps updating.

## Automation examples

The entity IDs below are named after the station, so replace `alfen`
with your station's name. On a two-socket station, use the entities of
the socket you want, such as `socket_2`.

### Notify when charging stops

Whether the car is full, the session was stopped or the car was
unplugged:

```yaml
alias: "Alfen charging stopped"
triggers:
  - trigger: state
    entity_id: sensor.alfen_socket_1_mode_3_state
    from: "c2"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_device
    data:
      title: "Charging stopped"
      message: "The car stopped charging."
```

### Notify when a plugged-in car doesn't charge

A car that is plugged in but not charging is easy to miss until the
next morning, for example when the station waits for authorization or
the car's own schedule hasn't started. A car that finished charging also
goes back to `b1` or `b2`, so the trigger skips changes that come from a
charging state:

```yaml
alias: "Alfen car plugged in but not charging"
triggers:
  - trigger: state
    entity_id: sensor.alfen_socket_1_mode_3_state
    not_from:
      - "c1"
      - "c2"
      - "d1"
      - "d2"
    to:
      - "b1"
      - "b2"
    for:
      minutes: 15
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_device
    data:
      title: "Car not charging"
      message: >
        The car has been plugged in for 15 minutes but isn't charging.
```

## Data updates

The integration polls the station every 10 seconds.

## Known limitations

- When the station gets a new IP address, Home Assistant updates it when
  it discovers the station again. If it isn't discovered, choose
  **Reconfigure** on the integration entry and enter the new host.

## Troubleshooting

### Setup fails with "Failed to connect"

- The Active Load Balancing license is unlocked, and Active Load
  Balancing is on with Energy Management System as its data source.
  Without these the station accepts no Modbus TCP connections at all.
- On firmware that has it, **Allow reading** is on.
- The host is correct.
- No more than one other system reads the station over Modbus.

### The station is not discovered

- The station is set up for Modbus as described in
  [Charging station settings](#charging-station-settings); a station
  that doesn't answer over Modbus is not offered.
- Home Assistant and the station are on the same network. mDNS doesn't
  cross into other networks or VLANs on its own.

You can always add the station by its host instead.

### Setting a max current fails

- Active Load Balancing uses Energy Management System as its data
  source; the station only takes max currents in that mode.
- On firmware that has them, **Allow writing maximum currents** and
  **Enable sockets** (or **Enable Smart Charging Network** for the
  network's phases) are on.
- The max current is 0 A or at least 6 A.

### A different charging station now answers at this address

The station at the configured address has a different serial number
than the one that was added, for example after it was replaced or its IP
address went to another station. If your station moved to another
address, choose **Reconfigure** and enter its new host. If it was
replaced, remove the integration entry and add the new station.

### Reporting an issue

Download the diagnostics from the integration entry's menu and attach
them to your issue. They hold every register the station serves, read
fresh, and the max currents Home Assistant holds. The host and serial
number are left out.

## Removing the integration

Remove it from **Settings > Devices & services** like any other
integration. Afterwards you can set the Active Load Balancing data
source in ACE Service Installer back to what it was, or turn Active Load
Balancing off if you only turned it on for this integration.

## Development

```shell
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

See [RELEASING.md](RELEASING.md) for how to publish a release.
