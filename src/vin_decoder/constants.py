"""VIN decoding constants — transliteration values, WMI mappings, year codes."""

TRANSLITERATION = {
    "A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8,
    "J": 1, "K": 2, "L": 3, "M": 4, "N": 5, "P": 7, "R": 9,
    "S": 2, "T": 3, "U": 4, "V": 5, "W": 6, "X": 7, "Y": 8, "Z": 9,
    "0": 0, "1": 1, "2": 2, "3": 3, "4": 4,
    "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
}

POSITION_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]

YEAR_CODES = {
    "A": [1980, 2010], "B": [1981, 2011], "C": [1982, 2012],
    "D": [1983, 2013], "E": [1984, 2014], "F": [1985, 2015],
    "G": [1986, 2016], "H": [1987, 2017], "J": [1988, 2018],
    "K": [1989, 2019], "L": [1990, 2020], "M": [1991, 2021],
    "N": [1992, 2022], "P": [1993, 2023], "R": [1994, 2024],
    "S": [1995, 2025], "T": [1996, 2026], "V": [1997, 2027],
    "W": [1998, 2028], "X": [1999, 2029], "Y": [2000, 2030],
    "1": [2001, 2031], "2": [2002, 2032], "3": [2003, 2033],
    "4": [2004, 2034], "5": [2005, 2035], "6": [2006, 2036],
    "7": [2007, 2037], "8": [2008, 2038], "9": [2009, 2039],
}

# World Manufacturer Identifiers — synthetic mappings for this engagement
WMI_REGISTRY = {
    "1G1": {"manufacturer": "Chevrolet", "country": "United States"},
    "1GC": {"manufacturer": "Chevrolet Truck", "country": "United States"},
    "1GT": {"manufacturer": "GMC Truck", "country": "United States"},
    "1G6": {"manufacturer": "Cadillac", "country": "United States"},
    "1FA": {"manufacturer": "Ford", "country": "United States"},
    "1FM": {"manufacturer": "Ford SUV/MPV", "country": "United States"},
    "1FT": {"manufacturer": "Ford Truck", "country": "United States"},
    "2G1": {"manufacturer": "Chevrolet", "country": "Canada"},
    "2T1": {"manufacturer": "Toyota", "country": "Canada"},
    "3FA": {"manufacturer": "Ford", "country": "Mexico"},
    "3VW": {"manufacturer": "Volkswagen", "country": "Mexico"},
    "4T1": {"manufacturer": "Toyota", "country": "United States"},
    "4T3": {"manufacturer": "Toyota SUV", "country": "United States"},
    "5YJ": {"manufacturer": "Tesla", "country": "United States"},
    "5YK": {"manufacturer": "Tesla", "country": "United States"},
    "7A4": {"manufacturer": "Tesla", "country": "United States"},
    "JHM": {"manufacturer": "Honda", "country": "Japan"},
    "JTD": {"manufacturer": "Toyota", "country": "Japan"},
    "JN1": {"manufacturer": "Nissan", "country": "Japan"},
    "KMH": {"manufacturer": "Hyundai", "country": "South Korea"},
    "KNA": {"manufacturer": "Kia", "country": "South Korea"},
    "WBA": {"manufacturer": "BMW", "country": "Germany"},
    "WBS": {"manufacturer": "BMW M", "country": "Germany"},
    "WDB": {"manufacturer": "Mercedes-Benz", "country": "Germany"},
    "WDD": {"manufacturer": "Mercedes-Benz", "country": "Germany"},
    "WF0": {"manufacturer": "Ford", "country": "Germany"},
    "WVW": {"manufacturer": "Volkswagen", "country": "Germany"},
    "WAU": {"manufacturer": "Audi", "country": "Germany"},
    "YV1": {"manufacturer": "Volvo", "country": "Sweden"},
    "ZFF": {"manufacturer": "Ferrari", "country": "Italy"},
    "SAL": {"manufacturer": "Land Rover", "country": "United Kingdom"},
    "SAJ": {"manufacturer": "Jaguar", "country": "United Kingdom"},
}

VEHICLE_TYPES = {
    "1": "Passenger Car",
    "2": "Multipurpose Passenger Vehicle (MPV)",
    "3": "Truck",
    "4": "Bus",
    "5": "Trailer",
    "6": "Incomplete Vehicle",
    "7": "Motorcycle",
    "8": "Low Speed Vehicle",
}

# Position 7 in VIN often indicates vehicle type/body for many manufacturers
BODY_CLASSES = {
    "A": "Sedan (2-door)",
    "B": "Sedan (4-door)",
    "C": "Coupe",
    "D": "Convertible",
    "E": "SUV",
    "F": "Hatchback",
    "G": "Wagon",
    "H": "Truck (Regular Cab)",
    "J": "Truck (Extended Cab)",
    "K": "Truck (Crew Cab)",
    "L": "Van",
    "M": "Minivan",
    "N": "Crossover",
    "P": "Pickup",
}

VALID_CHARACTERS = set("ABCDEFGHJKLMNPRSTUVWXYZ0123456789")
