import csv
import random
from pathlib import Path


STATES = ["CA", "FL", "TX", "NY", "AZ", "GA", "NC", "WA"]
PROPERTY_TYPES = ["single_family", "condo", "townhome", "multi_family"]


def generate_rows(count=50):
    rows = []
    for index in range(1, count + 1):
        state = random.choice(STATES)
        property_type = random.choice(PROPERTY_TYPES)
        appraised_value = random.randint(180000, 950000)
        fico = random.randint(580, 790)
        ltv_ratio = random.uniform(0.55, 0.92)
        loan_amount = round(appraised_value * ltv_ratio, 2)

        rows.append(
            {
                "property_id": f"PROP-{index:04d}",
                "address_state": state,
                "property_type": property_type,
                "appraised_value": appraised_value,
                "loan_amount": loan_amount,
                "fico": fico,
            }
        )
    return rows


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "property_id",
                "address_state",
                "property_type",
                "appraised_value",
                "loan_amount",
                "fico",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    output_path = Path("sample_data/sample_property_tape.csv")
    rows = generate_rows(50)
    write_csv(output_path, rows)
    print(output_path)


if __name__ == "__main__":
    main()
