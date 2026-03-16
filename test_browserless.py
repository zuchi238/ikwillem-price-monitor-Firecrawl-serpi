"""
Simpele test: geef 3 EANs met productnamen, haal prijzen op via Tweakers Pricewatch.
Tweakers zoekt niet op EAN, dus we zoeken op productnaam.
"""
from tweakers import TweakersClient

# 3 test-producten — populaire modellen die nog verkocht worden
PRODUCTEN = [
    {"ean": "8806095353555", "zoek": "Samsung WW90T534AAW"},
    {"ean": "4242005364916", "zoek": "Bosch WGG244ZINL"},
    {"ean": "8710103993919", "zoek": "Philips Airfryer XXL HD9285"},
]


def main():
    client = TweakersClient()
    print("\nTweakers Pricewatch — prijstest met 3 producten")
    print("=" * 75)

    for product in PRODUCTEN:
        ean = product["ean"]
        zoek = product["zoek"]
        print(f"\nZoekterm: {zoek}")
        print("-" * 55)

        results = client.search(zoek)
        if not results:
            print("  Geen resultaat gevonden")
            continue

        hit = results[0]
        print(f"  Gevonden: {hit.name}")

        info, offers = client.get_product_details(hit.product_id)
        if info.brand:
            print(f"  Merk:     {info.brand}")
        if info.gtin:
            print(f"  EAN:      {', '.join(info.gtin)}")
        print(f"  Prijsrange: EUR {info.low_price} - EUR {info.high_price}  ({info.offer_count} winkels)")

        if offers:
            print(f"\n  {'Winkel':<25} {'Productprijs':>12} {'Verzending':>12} {'Totaal':>10}")
            print(f"  {'-'*25} {'-'*12} {'-'*12} {'-'*10}")
            for o in offers[:10]:
                print(f"  {o.shop_name:<25}  EUR {o.product_price:>7.2f}   EUR {o.shipping_cost:>7.2f}  EUR {o.price:>7.2f}")

    print(f"\n{'=' * 75}")
    print("Klaar!")


if __name__ == "__main__":
    main()
