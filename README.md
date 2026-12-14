# Romande Energie Costs – electricity bill tracking for Home Assistant

[![Validate](https://github.com/Patslayer1072/ha-romande-energie/actions/workflows/validate.yml/badge.svg)](https://github.com/Patslayer1072/ha-romande-energie/actions/workflows/validate.yml)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.1%2B-41BDF5)
![License](https://img.shields.io/badge/license-MIT-green)

*[Version française](README.fr.md)*

Turns the energy meters you already have in Home Assistant (P1 / smart-meter reader,
Shelly, inverter…) into **costs in CHF**, using the tariff items printed on a Swiss
electricity bill: energy, grid usage, federal / cantonal / municipal taxes, monthly fixed
costs and VAT, plus solar **feed-in revenue** with guarantees of origin.

It was written for **Romande Energie** customers (Vaud, Switzerland) – peak / off-peak
schedule, feed-in price per quarter, GO bonuses – but every price is an option, so it
works with any Swiss utility that bills the same way. Not affiliated with Romande Energie.

## Features

- **Single or double tariff** (peak “HP” / off-peak “HC”), with your own peak schedule,
  an optional workday sensor (public holidays), or the tariff registers of the meter.
- **Import cost** today / this month / this year / total, peak and off-peak.
- **Feed-in revenue** today / month / quarter / year / total, with winter and summer
  guarantees of origin, optional VAT, a **dynamic market price entity** (quarter-hour
  prices, EUR or CHF) and an estimate of the legal minimum remuneration top-up.
- **Current prices** (import and feed-in) with a breakdown in the attributes.
- **Monthly fixed costs** and an **estimated bill for the month**.
- **Bill forecast** for the month, quarter or year: measured part from the recorder,
  remaining part projected from last year or from recent days.
- Action `romande_energie_costs.estimate_costs` to compute any period, past or future.
- Long-term statistics friendly: the totals can be used in the Energy dashboard.
- French and English.

## Installation

### Marketplace (Home Assistant 2026.11+) or HACS

[![Open in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Patslayer1072&repository=ha-romande-energie&category=integration)

1. **Settings → Marketplace**, search for **Romande Energie Costs** (with HACS: open HACS and search
   for it), or use the button above.
2. Install it, then restart Home Assistant.

If it does not show up in the search, add the repository yourself: **Settings →
Marketplace → Add from link** (or HACS → ⋮ → Custom repositories), paste
`https://github.com/Patslayer1072/ha-romande-energie`, type *Integration*.

### Manual

Copy `custom_components/romande_energie_costs` into `/config/custom_components/` and restart.

## Setup

**Settings → Devices & services → Add integration → Romande Energie Costs**

| Field | |
| --- | --- |
| Tariff type | *Single* or *Double* (peak / off-peak). |
| Grid import | Cumulative energy sensor (kWh). With a P1 reader, the tariff 1 register. |
| Off-peak register | Optional: tariff 2 register. Peak / off-peak then come from the meter instead of the schedule. |
| Grid export | Optional: cumulative feed-in sensor (or tariff 1 export register). |
| Second export register | Optional: tariff 2 export register, added to the first. |

Then open **Configure** and copy the prices from your bill or from your municipality's
tariff sheet. **All prices start at 0 on purpose** – nothing is guessed.

| Section | Items |
| --- | --- |
| Energy | Peak / single rate, off-peak (ct/kWh, excl. VAT) |
| Grid usage | Peak / single rate, off-peak (ct/kWh) |
| Taxes and fees | Federal grid surcharge, winter reserve, other federal, cantonal tax, cantonal fee, municipal fee, specific municipal tax, other (ct/kWh) |
| Monthly fixed costs | Subscription, metering point, fixed taxes (CHF/month, excl. VAT) |
| VAT | Rate (default 8.1 %) and items exempt from VAT |
| Feed-in | Base price per quarter, GO bonus winter / summer, VAT on feed-in, dynamic price entity, EUR → CHF rate, legal minimum remuneration |
| Peak hours schedule | Days, start, end (default Mon–Fri 17:00–22:00), workday sensor |
| Forecast | Period, method (*last year* or *recent days*), reference days, backup meters for history |
| Dynamic tariff | Entity giving the all-in import price (replaces the tariff items) |

Prices and schedules change every year: update the options in January (or whenever your
utility publishes new tariffs). Costs already counted are kept.

## Entities

Device **Romande Energie**:

| Entity | |
| --- | --- |
| Current import price, current feed-in price | CHF/kWh, breakdown in the attributes |
| Tariff period | `hp` / `hc` |
| Import cost today / this month / this year / total (+ peak and off-peak totals) | CHF |
| Feed-in revenue today / month / quarter / year / total | CHF |
| Average feed-in market price (quarter), minimum remuneration top-up (quarter) | with a dynamic price entity |
| Monthly fixed costs, estimated bill this month | CHF |
| Import energy peak / off-peak | kWh |
| Bill forecast | CHF, details in the attributes |
| Button *Reset counters* | disabled by default; clears the counters (not the history) |

## Action

```yaml
action: romande_energie_costs.estimate_costs
data:
  config_entry_id: <your entry>
  start: "2026-10-01 00:00:00"
  end: "2027-01-01 00:00:00"
  method: last_year      # or recent
  reference_days: 28
response_variable: estimate
```

Returns import kWh and cost (peak / off-peak), feed-in kWh and revenue, fixed costs and the
net bill, split into the measured part and the projected part.

## How costs are counted

Every time a meter increases, the delta is valued at the price in force at that moment
(peak or off-peak, current quarter for feed-in) and added to the counters. Meter resets
and implausible jumps are ignored. Counters are saved regularly and survive restarts.

## License

[MIT](LICENSE)
