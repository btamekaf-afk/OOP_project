import requests

URL = "https://world.openfoodfacts.org/cgi/search.pl"
HEADERS = {"User-Agent": "StudentKBJU/1.0 (ponomarevgleb322@gmail.com)"}


def search_off(query):
    params = {"search_terms": query, "search_simple": 1, "action": "process",
              "json": 1, "page_size": 10,
              "fields": "product_name,nutriments"}
    response = requests.get(URL, params=params, headers=HEADERS, timeout=10)
    response.raise_for_status()

    results = []
    for item in response.json().get("products", []):
        n = item.get("nutriments", {})
        if item.get("product_name") and "energy-kcal_100g" in n:
            results.append({
                "name": item["product_name"],
                "kcal": n["energy-kcal_100g"],
                "protein": n.get("proteins_100g", 0),
                "fat": n.get("fat_100g", 0),
                "carbs": n.get("carbohydrates_100g", 0),
            })
    return results