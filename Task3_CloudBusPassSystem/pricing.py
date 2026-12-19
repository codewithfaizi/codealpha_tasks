# all prices are whole rupees (PKR), no floats, so totals never drift
BASE_FARE = 20
PER_KM = 5
MIN_FARE = 30

# times = how many single fares the pass costs, days = how long it is valid
PASS_TYPES = {
    "single": {"times": 1, "days": 1},
    "day": {"times": 3, "days": 1},
    "week": {"times": 12, "days": 7},
    "month": {"times": 40, "days": 30},
}

# percent off
RIDER_DISCOUNT = {"adult": 0, "student": 25, "senior": 50}


def work_out_price(km, pass_type, rider_type):
    ride_fare = max(MIN_FARE, int(round(BASE_FARE + PER_KM * km)))
    gross = ride_fare * PASS_TYPES[pass_type]["times"]
    discount = gross * RIDER_DISCOUNT[rider_type] // 100
    return {
        "distance_km": km,
        "ride_fare": ride_fare,
        "pass_total": gross,
        "discount": discount,
        "price": gross - discount,
    }
