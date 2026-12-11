"""Generates the templated half of the evaluation dataset.

Near-identical documents are what makes retrieval hard in real companies: six leave policies
that differ in a few numbers, or twelve data sheets of one product family. Generating them
from tables guarantees that the labels are right. The output is deterministic and committed;
CI runs ``python eval/generate_dataset.py --check`` to verify that it is up to date.
"""

import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent / "dataset"

LEAVE = [
    # country, leave days, carry-over limit, carry-over deadline, sick note after, parental weeks,
    # notice period, public holidays, contact
    ("Norway", 25, 10, "31 March", 3, 49, "two weeks", 12, "Astrid Lund"),
    ("Germany", 30, 5, "31 March", 1, 14, "three weeks", 11, "Jonas Weber"),
    ("France", 27, 6, "31 May", 2, 16, "four weeks", 11, "Camille Laurent"),
    ("Spain", 23, 4, "31 January", 3, 19, "three weeks", 14, "Lucia Navarro"),
    ("Poland", 26, 8, "30 September", 1, 20, "two weeks", 13, "Marek Zielinski"),
    ("Canada", 20, 3, "30 April", 5, 17, "four weeks", 10, "Sophie Tremblay"),
]

PRODUCTS = [
    # model, purpose, range, accuracy, power, battery months, interface, temp range, weight, price
    ("CO2-110", "carbon dioxide in offices", "400 to 2000 ppm", "50 ppm", "0.4 W", 18, "Bluetooth", "0 to 45", 85, 89),
    ("CO2-120", "carbon dioxide in schools", "400 to 5000 ppm", "40 ppm", "0.6 W", 24, "LoRaWAN", "0 to 50", 110, 129),
    ("CO2-210", "carbon dioxide in greenhouses", "0 to 10000 ppm", "75 ppm", "0.9 W", 12, "RS-485", "-10 to 60", 240, 215),
    ("CO2-310", "carbon dioxide in breweries", "0 to 50000 ppm", "300 ppm", "1.1 W", 9, "4-20 mA", "-5 to 55", 390, 340),
    ("TH-100", "temperature and humidity indoors", "0 to 60 degrees Celsius", "0.3 degrees", "0.1 W", 36, "Bluetooth", "0 to 60", 40, 35),
    ("TH-150", "temperature and humidity outdoors", "-40 to 80 degrees Celsius", "0.2 degrees", "0.1 W", 48, "LoRaWAN", "-40 to 80", 130, 79),
    ("TH-190", "temperature in cold chains", "-90 to 40 degrees Celsius", "0.5 degrees", "0.2 W", 15, "NB-IoT", "-90 to 40", 95, 149),
    ("PM-200", "fine dust indoors", "0 to 500 micrograms per cubic metre", "10 percent", "1.5 W", 6, "Bluetooth", "5 to 40", 160, 119),
    ("PM-260", "fine dust at construction sites", "0 to 2000 micrograms per cubic metre", "8 percent", "2.2 W", 4, "LTE-M", "-20 to 55", 620, 389),
    ("NS-300", "noise in factories", "35 to 130 decibels", "1.5 decibels", "0.8 W", 10, "RS-485", "-20 to 60", 210, 259),
    ("NS-340", "noise near roads", "30 to 120 decibels", "1 decibel", "0.7 W", 14, "LoRaWAN", "-30 to 60", 310, 299),
    ("WL-400", "water level in tanks", "0.1 to 8 metres", "5 millimetres", "0.5 W", 30, "NB-IoT", "-25 to 65", 450, 275),
]

ERRORS = [
    # code, component, meaning, action
    ("E-1001", "power", "Supply voltage below minimum", "Check the adapter and the cable"),
    ("E-1002", "power", "Supply voltage above maximum", "Disconnect immediately and replace the adapter"),
    ("E-1007", "power", "Battery below ten percent", "Replace the battery within one week"),
    ("E-1013", "power", "Battery temperature too high", "Move the device out of the sun"),
    ("E-2001", "network", "No wireless signal", "Move the device closer to the access point"),
    ("E-2004", "network", "Wrong network password", "Enter the password again in the app"),
    ("E-2009", "network", "Clock not synchronised", "Allow outgoing traffic on UDP port 123"),
    ("E-2015", "network", "Certificate rejected", "Install firmware 5.0.0 or later"),
    ("E-2016", "network", "Address conflict on the local network", "Assign a different fixed address"),
    ("E-3002", "co2 sensor", "Reading out of range", "Ventilate and wait ten minutes"),
    ("E-3005", "co2 sensor", "Lamp intensity too low", "Replace the sensor module"),
    ("E-3011", "co2 sensor", "Calibration overdue", "Book a technician visit"),
    ("E-3102", "dust sensor", "Fan blocked", "Clean the air inlet with a soft brush"),
    ("E-3105", "dust sensor", "Laser worn out", "Replace the dust module"),
    ("E-3201", "gas cell", "Cell not detected", "Insert the cell until it clicks"),
    ("E-3204", "gas cell", "Cell past its service life", "Replace the cell and wait 12 hours"),
    ("E-4102", "relay", "Relay 1 does not close", "Check the fuse F2 on the relay board"),
    ("E-4103", "relay", "Relay 2 does not close", "Check the fuse F3 on the relay board"),
    ("E-4110", "relay", "Relay stuck in closed position", "Replace the relay board"),
    ("E-5001", "storage", "Memory almost full", "Restore the connection so that data is uploaded"),
    ("E-5003", "storage", "Memory defective", "Return the device for repair"),
    ("E-6001", "firmware", "Update interrupted", "Keep the device powered and start the update again"),
    ("E-6004", "firmware", "Image signature invalid", "Download the image again from the support portal"),
    ("E-6010", "firmware", "Version older than installed", "Choose a newer version"),
]  # fmt: skip


def leave_policy(row: tuple) -> str:
    country, days, carry, deadline, sick, parental, notice, holidays, contact = row
    return f"""# Leave Policy: {country}

This policy applies to employees of Halvorsen Instruments with a contract in {country}.

## Annual leave

Full-time employees in {country} receive {days} days of paid annual leave per calendar year. Part-time employees receive a proportional share. New employees earn one twelfth of the yearly amount for each completed month.

Request leave in the PeopleHub system at least {notice} in advance. The manager answers within five working days.

## Carrying leave over

Up to {carry} unused days may be carried over into the next year. They must be taken by {deadline}; days that remain after that date are lost.

## Illness

Inform your manager before 09:30 on the first day of illness. A medical certificate is required when the absence lasts longer than {sick} {"day" if sick == 1 else "days"}.

## Parental leave

Parents receive {parental} weeks of parental leave on full pay. The leave may be split into two parts within the first year after birth or adoption.

## Public holidays

The office observes {holidays} public holidays per year. Holidays that fall on a weekend are not moved to a working day.

## Contact

The human resources contact for {country} is {contact}.
"""


def datasheet(row: tuple) -> str:
    model, purpose, span, accuracy, power, battery, interface, temperature, weight, price = row
    return f"""# Data Sheet {model}

The {model} is a compact sensor for measuring {purpose}. It belongs to the Halvorsen field sensor family.

## Measurement

Measuring range: {span}.
Accuracy: plus or minus {accuracy}.
Measuring interval: adjustable from one minute to 24 hours.

## Power

Average power consumption: {power}.
Battery life: {battery} months at a measuring interval of ten minutes.

## Communication

Interface: {interface}.
Readings are encrypted on the device before they are sent.

## Mechanical data

Operating temperature: {temperature} degrees Celsius.
Weight: {weight} grams including battery.

## Ordering

List price: {price} EUR without tax. The minimum order quantity is five units.
"""


def error_csv() -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["code", "component", "meaning", "action"])
    writer.writerows(ERRORS)
    return buffer.getvalue()


def questions() -> list[dict]:
    leave = {row[0]: row for row in LEAVE}
    product = {row[0]: row for row in PRODUCTS}
    error = {row[0]: row for row in ERRORS}

    def policy(country: str, quote: str) -> dict:
        return {"document": f"leave-policy-{country.lower()}.md", "quote": quote}

    def sheet(model: str, quote: str) -> dict:
        return {"document": f"datasheet-{model.lower()}.md", "quote": quote}

    def code(name: str) -> dict:
        _, component, meaning, action = error[name]
        quote = f"code: {name}; component: {component}; meaning: {meaning}; action: {action}"
        return {"document": "error-codes.csv", "quote": quote}

    def carry(country: str) -> dict:
        row = leave[country]
        quote = f"Up to {row[2]} unused days may be carried over into the next year. They must be taken by {row[3]}"
        return policy(country, quote)

    items = [
        ("distractor", "How many days of paid holiday does a full-time employee in Poland get?",
         [policy("Poland", "receive 26 days of paid annual leave")], "26 days.", ["26"]),
        ("distractor", "By when must leftover vacation from last year be used in Spain?",
         [carry("Spain")], "By 31 January.", ["31 January"]),
        ("distractor", "When does someone working in Canada have to hand in a doctor's note?",
         [policy("Canada", "A medical certificate is required when the absence lasts longer than 5 days")],
         "When the absence lasts longer than five days.", ["5"]),
        ("distractor", "How long is paid parental leave for staff in France?",
         [policy("France", "Parents receive 16 weeks of parental leave on full pay")], "16 weeks.", ["16"]),
        ("distractor", "Who should I contact in HR if I work in Germany?",
         [policy("Germany", "The human resources contact for Germany is Jonas Weber")], "Jonas Weber.", ["Jonas Weber"]),
        ("distractor", "How far ahead must employees in Norway ask for time off?",
         [policy("Norway", "Request leave in the PeopleHub system at least two weeks in advance")], "Two weeks.", ["two weeks"]),
        ("distractor", "How long does the battery of the TH-150 last?",
         [sheet("TH-150", "Battery life: 48 months")], "48 months.", ["48"]),
        ("distractor", "What does the NS-340 cost?", [sheet("NS-340", "List price: 299 EUR")], "299 EUR.", ["299"]),
        ("distractor", "How precise is the CO2-210?",
         [sheet("CO2-210", "Accuracy: plus or minus 75 ppm")], "Plus or minus 75 ppm.", ["75"]),
        ("distractor", "Which interface does the PM-260 use to send its data?",
         [sheet("PM-260", "Interface: LTE-M")], "LTE-M.", ["LTE-M"]),
        ("distractor", "How heavy is the WL-400?",
         [sheet("WL-400", "Weight: 450 grams")], "450 grams.", ["450"]),
        ("distractor", "What is the highest concentration the CO2-310 can measure?",
         [sheet("CO2-310", "Measuring range: 0 to 50000 ppm")], "50000 ppm.", ["50000"]),
        ("semantic", "Which sensor suits a freezer truck that goes far below minus fifty degrees?",
         [sheet("TH-190", "is a compact sensor for measuring temperature in cold chains")], "The TH-190.", ["TH-190"]),
        ("semantic", "We want to monitor how loud the traffic is outside our building. Which product fits?",
         [sheet("NS-340", "is a compact sensor for measuring noise near roads")], "The NS-340.", ["NS-340"]),
        ("lexical", "What does error E-4102 mean?", [code("E-4102")], "Relay 1 does not close.", ["Relay 1"]),
        ("lexical", "E-2009 action", [code("E-2009")], "Allow outgoing traffic on UDP port 123.", ["123"]),
        ("lexical", "How do I fix E-6004?", [code("E-6004")], "Download the image again from the support portal.", ["support portal"]),
        ("lexical", "Error E-3105", [code("E-3105")], "The laser is worn out; replace the dust module.", ["dust module"]),
        ("semantic", "The gadget complains that the propeller cannot turn. What should I clean?",
         [code("E-3102")], "The air inlet, with a soft brush.", ["air inlet"]),
        ("multi", "Who gets more annual leave, employees in Germany or in Canada?",
         [policy("Germany", "receive 30 days of paid annual leave"), policy("Canada", "receive 20 days of paid annual leave")],
         "Germany: 30 days compared with 20 in Canada.", ["30", "20"]),
        ("multi", "Compare the battery life of the CO2-110 and the CO2-120.",
         [sheet("CO2-110", "Battery life: 18 months"), sheet("CO2-120", "Battery life: 24 months")],
         "18 months for the CO2-110 and 24 months for the CO2-120.", ["18", "24"]),
        ("multi", "What is the price difference between the PM-200 and the PM-260?",
         [sheet("PM-200", "List price: 119 EUR"), sheet("PM-260", "List price: 389 EUR")],
         "270 EUR (119 EUR and 389 EUR).", ["119", "389"]),
        # The document family exists, but this member does not: the closest text is a trap.
        ("unanswerable", "How many days of annual leave do employees in Italy receive?", [], "", []),
        ("unanswerable", "What is the battery life of the CO2-450?", [], "", []),
        ("unanswerable", "What does error E-7003 mean?", [], "", []),
        ("unanswerable", "What is the list price of the TH-175?", [], "", []),
    ]  # fmt: skip
    for _, _, evidence, _, _ in items:
        for entry in evidence:
            model = entry["document"].removeprefix("datasheet-").removesuffix(".md").upper()
            assert not entry["document"].startswith("datasheet") or model in product
    seen: dict[str, int] = {}
    result = []
    for number, (category, question, evidence, answer, expected) in enumerate(items, start=1):
        # Alternate within each category so that both splits have the same mix.
        seen[category] = seen.get(category, 0) + 1
        result.append(
            {
                "id": f"t{number:02}",
                "question": question,
                "category": category,
                "split": "dev" if seen[category] % 2 else "test",
                "evidence": evidence,
                "reference_answer": answer,
                "expected": expected,
            }
        )
    return result


def build() -> dict[Path, str]:
    files = {ROOT / "documents" / f"leave-policy-{r[0].lower()}.md": leave_policy(r) for r in LEAVE}
    files |= {ROOT / "documents" / f"datasheet-{r[0].lower()}.md": datasheet(r) for r in PRODUCTS}
    files[ROOT / "documents" / "error-codes.csv"] = error_csv()
    lines = [json.dumps(q, ensure_ascii=False) for q in questions()]
    files[ROOT / "questions" / "templated.jsonl"] = "\n".join(lines) + "\n"
    return files


def main() -> None:
    files = build()
    if "--check" in sys.argv:
        stale = [
            path.name
            for path, content in files.items()
            if not path.exists() or path.read_text(encoding="utf-8") != content
        ]
        if stale:
            sys.exit(f"Out of date, run eval/generate_dataset.py: {', '.join(stale)}")
        return
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
