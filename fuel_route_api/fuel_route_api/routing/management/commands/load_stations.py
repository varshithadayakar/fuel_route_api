import csv
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from routing import gazetteer
from routing.models import FuelStation
from routing.stations import reset_index


class Command(BaseCommand):
    help = "Import fuel stations from the price CSV and place them using the offline US gazetteer."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=str(settings.FUEL_ROUTE["STATIONS_CSV"]))

    def handle(self, *args, **opts):
        try:
            fh = open(opts["csv"], newline="", encoding="utf-8-sig")
        except OSError as exc:
            raise CommandError(f"Cannot open CSV: {exc}")

        best: dict[int, dict] = {}
        total = non_us = 0
        with fh:
            for row in csv.DictReader(fh):
                total += 1
                state = row["State"].strip().upper()
                if state not in gazetteer.US_STATE_CODES:
                    non_us += 1  # the file also contains Canadian truck stops
                    continue
                oid, price = int(row["OPIS Truckstop ID"]), Decimal(row["Retail Price"])
                # Same OPIS id appears several times (name variants): keep the cheapest listing.
                if oid not in best or price < best[oid]["retail_price"]:
                    best[oid] = dict(
                        opis_id=oid, name=row["Truckstop Name"].strip(), address=row["Address"].strip(),
                        city=row["City"].strip(), state=state, rack_id=int(row["Rack ID"] or 0) or None,
                        retail_price=price,
                    )

        stations, unplaced = [], []
        for rec in best.values():
            hit = gazetteer.lookup(rec["city"], rec["state"])
            if hit is None:
                unplaced.append(rec)
                continue
            stations.append(FuelStation(latitude=hit[0], longitude=hit[1], **rec))

        FuelStation.objects.all().delete()
        FuelStation.objects.bulk_create(stations, batch_size=1000)
        reset_index()
        self.stdout.write(self.style.SUCCESS(
            f"Rows read: {total} | non-US skipped: {non_us} | unique US stations: {len(best)} | "
            f"loaded: {len(stations)} | could not place: {len(unplaced)}"
        ))
        for rec in unplaced:
            self.stdout.write(f"  unplaced: {rec['name']} - {rec['city']}, {rec['state']}")
