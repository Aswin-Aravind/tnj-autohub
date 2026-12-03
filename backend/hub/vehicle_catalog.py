"""
Comprehensive India + Global Car & Two-Wheeler Brand/Model Catalog,
Live NHTSA vPIC Lookup Fallback, and Automatic Vehicle Class Classifier.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any

from .models import Vehicle

CLASS_LABELS = dict(Vehicle.VehicleClass.choices)

# Format:
# {
#   "brand": str,
#   "vehicle_type": "CAR" | "BIKE",
#   "default_class": Vehicle.VehicleClass code,
#   "aliases": [str, ...],
#   "models": [(model_name, vehicle_class), ...],
# }
BRAND_CATALOG: list[dict[str, Any]] = [
    # ===========================
    # MASS-MARKET & INDIA CARS
    # ===========================
    {
        "brand": "Maruti Suzuki",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": ["maruti", "suzuki cars", "nexa", "arena"],
        "models": [
            ("Alto 800", "HATCHBACK"),
            ("Alto K10", "HATCHBACK"),
            ("S-Presso", "HATCHBACK"),
            ("Celerio", "HATCHBACK"),
            ("WagonR", "HATCHBACK"),
            ("Ignis", "HATCHBACK"),
            ("Swift", "HATCHBACK"),
            ("Baleno", "HATCHBACK"),
            ("Ritz", "HATCHBACK"),
            ("A-Star", "HATCHBACK"),
            ("Zen Estilo", "HATCHBACK"),
            ("Alto", "HATCHBACK"),
            ("800", "HATCHBACK"),
            ("Dzire", "SEDAN"),
            ("Swift Dzire", "SEDAN"),
            ("Ciaz", "SEDAN"),
            ("SX4", "SEDAN"),
            ("Esteem", "SEDAN"),
            ("Fronx", "COMPACT_SUV"),
            ("Brezza", "COMPACT_SUV"),
            ("Vitara Brezza", "COMPACT_SUV"),
            ("Grand Vitara", "COMPACT_SUV"),
            ("Jimny", "COMPACT_SUV"),
            ("S-Cross", "COMPACT_SUV"),
            ("Gypsy", "COMPACT_SUV"),
            ("Ertiga", "FULL_SUV"),
            ("XL6", "FULL_SUV"),
            ("Invicto", "FULL_SUV"),
            ("Eeco", "FULL_SUV"),
            ("Omni", "HATCHBACK"),
        ],
    },
    {
        "brand": "Hyundai",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": [],
        "models": [
            ("Santro", "HATCHBACK"),
            ("Eon", "HATCHBACK"),
            ("i10", "HATCHBACK"),
            ("Grand i10", "HATCHBACK"),
            ("Grand i10 Nios", "HATCHBACK"),
            ("i20", "HATCHBACK"),
            ("i20 N Line", "HATCHBACK"),
            ("Getz", "HATCHBACK"),
            ("Aura", "SEDAN"),
            ("Xcent", "SEDAN"),
            ("Verna", "SEDAN"),
            ("Accent", "SEDAN"),
            ("Elantra", "SEDAN"),
            ("Sonata", "SEDAN"),
            ("Ioniq 6", "LUXURY"),
            ("Exter", "COMPACT_SUV"),
            ("Venue", "COMPACT_SUV"),
            ("Venue N Line", "COMPACT_SUV"),
            ("Creta", "COMPACT_SUV"),
            ("Creta Electric", "COMPACT_SUV"),
            ("Creta N Line", "COMPACT_SUV"),
            ("i20 Active", "COMPACT_SUV"),
            ("Kona Electric", "COMPACT_SUV"),
            ("Alcazar", "FULL_SUV"),
            ("Tucson", "FULL_SUV"),
            ("Santa Fe", "FULL_SUV"),
            ("Ioniq 5", "LUXURY"),
            ("Palisade", "FULL_SUV"),
        ],
    },
    {
        "brand": "Tata",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": ["tata motors"],
        "models": [
            ("Nano", "HATCHBACK"),
            ("Indica", "HATCHBACK"),
            ("Indica Vista", "HATCHBACK"),
            ("Bolt", "HATCHBACK"),
            ("Tiago", "HATCHBACK"),
            ("Tiago EV", "HATCHBACK"),
            ("Tiago NRG", "HATCHBACK"),
            ("Altroz", "HATCHBACK"),
            ("Indigo", "SEDAN"),
            ("Zest", "SEDAN"),
            ("Tigor", "SEDAN"),
            ("Tigor EV", "SEDAN"),
            ("Manza", "SEDAN"),
            ("Punch", "COMPACT_SUV"),
            ("Punch EV", "COMPACT_SUV"),
            ("Nexon", "COMPACT_SUV"),
            ("Nexon EV", "COMPACT_SUV"),
            ("Curvv", "COMPACT_SUV"),
            ("Curvv EV", "COMPACT_SUV"),
            ("Sierra", "FULL_SUV"),
            ("Harrier", "FULL_SUV"),
            ("Safari", "FULL_SUV"),
            ("Hexa", "FULL_SUV"),
            ("Aria", "FULL_SUV"),
            ("Sumo", "FULL_SUV"),
        ],
    },
    {
        "brand": "Mahindra",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": ["m&m"],
        "models": [
            ("KUV100", "HATCHBACK"),
            ("e2oPlus", "HATCHBACK"),
            ("Verito", "SEDAN"),
            ("Logan", "SEDAN"),
            ("XUV300", "COMPACT_SUV"),
            ("XUV 3XO", "COMPACT_SUV"),
            ("XUV400 EV", "COMPACT_SUV"),
            ("TUV300", "COMPACT_SUV"),
            ("Bolero", "COMPACT_SUV"),
            ("Bolero Neo", "COMPACT_SUV"),
            ("Thar", "COMPACT_SUV"),
            ("Thar Roxx", "FULL_SUV"),
            ("Scorpio", "FULL_SUV"),
            ("Scorpio Classic", "FULL_SUV"),
            ("Scorpio-N", "FULL_SUV"),
            ("Marazzo", "FULL_SUV"),
            ("XUV500", "FULL_SUV"),
            ("XUV700", "FULL_SUV"),
            ("BE 6", "COMPACT_SUV"),
            ("XEV 9e", "FULL_SUV"),
            ("Alturas G4", "FULL_SUV"),
            ("Xylo", "FULL_SUV"),
        ],
    },
    {
        "brand": "Kia",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": [],
        "models": [
            ("Picanto", "HATCHBACK"),
            ("Rio", "HATCHBACK"),
            ("Forte", "SEDAN"),
            ("K5", "SEDAN"),
            ("Sonet", "COMPACT_SUV"),
            ("Syros", "COMPACT_SUV"),
            ("Seltos", "COMPACT_SUV"),
            ("Niro", "COMPACT_SUV"),
            ("Carens", "FULL_SUV"),
            ("Clavis", "FULL_SUV"),
            ("Sorento", "FULL_SUV"),
            ("Telluride", "FULL_SUV"),
            ("Carnival", "LUXURY"),
            ("EV6", "LUXURY"),
            ("EV9", "LUXURY"),
        ],
    },
    {
        "brand": "Toyota",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": [],
        "models": [
            ("Etios Liva", "HATCHBACK"),
            ("Glanza", "HATCHBACK"),
            ("Yaris", "SEDAN"),
            ("Etios", "SEDAN"),
            ("Corolla", "SEDAN"),
            ("Corolla Altis", "SEDAN"),
            ("Prius", "SEDAN"),
            ("Camry", "LUXURY"),
            ("Urban Cruiser", "COMPACT_SUV"),
            ("Urban Cruiser Taisor", "COMPACT_SUV"),
            ("Urban Cruiser Hyryder", "COMPACT_SUV"),
            ("RAV4", "COMPACT_SUV"),
            ("Rumion", "FULL_SUV"),
            ("Innova", "FULL_SUV"),
            ("Innova Crysta", "FULL_SUV"),
            ("Innova Hycross", "FULL_SUV"),
            ("Fortuner", "FULL_SUV"),
            ("Fortuner Legender", "FULL_SUV"),
            ("Hilux", "FULL_SUV"),
            ("Qualis", "FULL_SUV"),
            ("Land Cruiser", "LUXURY"),
            ("Land Cruiser Prado", "LUXURY"),
            ("Vellfire", "LUXURY"),
        ],
    },
    {
        "brand": "Honda",
        "vehicle_type": "CAR",
        "default_class": "SEDAN",
        "aliases": ["honda cars"],
        "models": [
            ("Brio", "HATCHBACK"),
            ("Jazz", "HATCHBACK"),
            ("Civic Hatchback", "HATCHBACK"),
            ("Amaze", "SEDAN"),
            ("City", "SEDAN"),
            ("City e:HEV", "SEDAN"),
            ("Civic", "SEDAN"),
            ("Accord", "LUXURY"),
            ("WR-V", "COMPACT_SUV"),
            ("Elevate", "COMPACT_SUV"),
            ("HR-V", "COMPACT_SUV"),
            ("BR-V", "FULL_SUV"),
            ("Mobilio", "FULL_SUV"),
            ("CR-V", "FULL_SUV"),
            ("Pilot", "FULL_SUV"),
        ],
    },
    {
        "brand": "Volkswagen",
        "vehicle_type": "CAR",
        "default_class": "SEDAN",
        "aliases": ["vw"],
        "models": [
            ("Polo", "HATCHBACK"),
            ("Polo GT", "HATCHBACK"),
            ("Golf", "HATCHBACK"),
            ("Ameo", "SEDAN"),
            ("Vento", "SEDAN"),
            ("Virtus", "SEDAN"),
            ("Jetta", "SEDAN"),
            ("Passat", "LUXURY"),
            ("Taigun", "COMPACT_SUV"),
            ("T-Roc", "COMPACT_SUV"),
            ("Tiguan", "FULL_SUV"),
            ("Touareg", "LUXURY"),
            ("ID.4", "COMPACT_SUV"),
        ],
    },
    {
        "brand": "Skoda",
        "vehicle_type": "CAR",
        "default_class": "SEDAN",
        "aliases": [],
        "models": [
            ("Fabia", "HATCHBACK"),
            ("Rapid", "SEDAN"),
            ("Slavia", "SEDAN"),
            ("Laura", "SEDAN"),
            ("Octavia", "SEDAN"),
            ("Superb", "LUXURY"),
            ("Kylaq", "COMPACT_SUV"),
            ("Kushaq", "COMPACT_SUV"),
            ("Kamiq", "COMPACT_SUV"),
            ("Yeti", "COMPACT_SUV"),
            ("Karoq", "COMPACT_SUV"),
            ("Kodiaq", "FULL_SUV"),
        ],
    },
    {
        "brand": "MG",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": ["mg motor", "morris garages"],
        "models": [
            ("Comet EV", "HATCHBACK"),
            ("Windsor EV", "COMPACT_SUV"),
            ("Astor", "COMPACT_SUV"),
            ("ZS EV", "COMPACT_SUV"),
            ("Hector", "FULL_SUV"),
            ("Hector Plus", "FULL_SUV"),
            ("Gloster", "FULL_SUV"),
            ("Majestor", "FULL_SUV"),
            ("Cyberster", "LUXURY"),
            ("M9", "LUXURY"),
        ],
    },
    {
        "brand": "Renault",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": [],
        "models": [
            ("Kwid", "HATCHBACK"),
            ("Pulse", "HATCHBACK"),
            ("Scala", "SEDAN"),
            ("Fluence", "SEDAN"),
            ("Kiger", "COMPACT_SUV"),
            ("Duster", "COMPACT_SUV"),
            ("Captur", "COMPACT_SUV"),
            ("Triber", "FULL_SUV"),
            ("Lodgy", "FULL_SUV"),
        ],
    },
    {
        "brand": "Nissan",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": [],
        "models": [
            ("Micra", "HATCHBACK"),
            ("Leaf", "HATCHBACK"),
            ("Sunny", "SEDAN"),
            ("Altima", "SEDAN"),
            ("Magnite", "COMPACT_SUV"),
            ("Kicks", "COMPACT_SUV"),
            ("Terrano", "COMPACT_SUV"),
            ("Rogue", "COMPACT_SUV"),
            ("X-Trail", "FULL_SUV"),
            ("Evalia", "FULL_SUV"),
            ("Patrol", "LUXURY"),
            ("GT-R", "LUXURY"),
        ],
    },
    {
        "brand": "Citroen",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": ["citroën"],
        "models": [
            ("C3", "HATCHBACK"),
            ("eC3", "HATCHBACK"),
            ("Basalt", "COMPACT_SUV"),
            ("C3 Aircross", "FULL_SUV"),
            ("Aircross", "FULL_SUV"),
            ("C5 Aircross", "FULL_SUV"),
        ],
    },
    {
        "brand": "Jeep",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": [],
        "models": [
            ("Compass", "COMPACT_SUV"),
            ("Meridian", "FULL_SUV"),
            ("Wrangler", "FULL_SUV"),
            ("Cherokee", "FULL_SUV"),
            ("Grand Cherokee", "LUXURY"),
        ],
    },
    {
        "brand": "Ford",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": [],
        "models": [
            ("Figo", "HATCHBACK"),
            ("Freestyle", "HATCHBACK"),
            ("Fiesta", "SEDAN"),
            ("Aspire", "SEDAN"),
            ("Ikon", "SEDAN"),
            ("Fusion", "SEDAN"),
            ("EcoSport", "COMPACT_SUV"),
            ("Escape", "COMPACT_SUV"),
            ("Bronco", "FULL_SUV"),
            ("Endeavour", "FULL_SUV"),
            ("Everest", "FULL_SUV"),
            ("Explorer", "FULL_SUV"),
            ("F-150", "FULL_SUV"),
            ("Ranger", "FULL_SUV"),
            ("Mustang", "LUXURY"),
            ("Mustang Mach-E", "LUXURY"),
        ],
    },
    {
        "brand": "Chevrolet",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": ["chevy"],
        "models": [
            ("Spark", "HATCHBACK"),
            ("Beat", "HATCHBACK"),
            ("Sail UVA", "HATCHBACK"),
            ("Sail", "SEDAN"),
            ("Aveo", "SEDAN"),
            ("Optra", "SEDAN"),
            ("Cruze", "SEDAN"),
            ("Malibu", "SEDAN"),
            ("Enjoy", "FULL_SUV"),
            ("Tavera", "FULL_SUV"),
            ("Captiva", "FULL_SUV"),
            ("Trailblazer", "FULL_SUV"),
            ("Tahoe", "FULL_SUV"),
            ("Camaro", "LUXURY"),
            ("Corvette", "LUXURY"),
        ],
    },
    {
        "brand": "Fiat",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": [],
        "models": [
            ("Palio", "HATCHBACK"),
            ("Punto", "HATCHBACK"),
            ("Punto Evo", "HATCHBACK"),
            ("500", "HATCHBACK"),
            ("Abarth Punto", "HATCHBACK"),
            ("Avventura", "COMPACT_SUV"),
            ("Urban Cross", "COMPACT_SUV"),
            ("Linea", "SEDAN"),
        ],
    },
    {
        "brand": "Datsun",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": [],
        "models": [
            ("redi-GO", "HATCHBACK"),
            ("GO", "HATCHBACK"),
            ("GO+", "FULL_SUV"),
        ],
    },
    {
        "brand": "Mitsubishi",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": [],
        "models": [
            ("Lancer", "SEDAN"),
            ("Cedia", "SEDAN"),
            ("Outlander", "FULL_SUV"),
            ("Pajero", "FULL_SUV"),
            ("Pajero Sport", "FULL_SUV"),
            ("Montero", "FULL_SUV"),
        ],
    },
    {
        "brand": "Force Motors",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": ["force"],
        "models": [
            ("Gurkha", "FULL_SUV"),
            ("Trax Cruiser", "FULL_SUV"),
            ("Urbania", "FULL_SUV"),
        ],
    },
    {
        "brand": "Isuzu",
        "vehicle_type": "CAR",
        "default_class": "FULL_SUV",
        "aliases": [],
        "models": [
            ("D-Max V-Cross", "FULL_SUV"),
            ("Hi-Lander", "FULL_SUV"),
            ("mu-X", "FULL_SUV"),
        ],
    },
    {
        "brand": "BYD",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": [],
        "models": [
            ("Dolphin", "HATCHBACK"),
            ("Seal", "SEDAN"),
            ("Atto 3", "COMPACT_SUV"),
            ("e6", "FULL_SUV"),
            ("eMax 7", "FULL_SUV"),
            ("Sealion 7", "LUXURY"),
        ],
    },
    {
        "brand": "Subaru",
        "vehicle_type": "CAR",
        "default_class": "COMPACT_SUV",
        "aliases": [],
        "models": [
            ("Impreza", "SEDAN"),
            ("WRX", "SEDAN"),
            ("Legacy", "SEDAN"),
            ("Crosstrek", "COMPACT_SUV"),
            ("Forester", "COMPACT_SUV"),
            ("Outback", "FULL_SUV"),
            ("Ascent", "FULL_SUV"),
        ],
    },
    {
        "brand": "Mazda",
        "vehicle_type": "CAR",
        "default_class": "SEDAN",
        "aliases": [],
        "models": [
            ("Mazda2", "HATCHBACK"),
            ("Mazda3", "SEDAN"),
            ("Mazda6", "SEDAN"),
            ("CX-3", "COMPACT_SUV"),
            ("CX-30", "COMPACT_SUV"),
            ("CX-5", "COMPACT_SUV"),
            ("CX-9", "FULL_SUV"),
            ("MX-5 Miata", "LUXURY"),
        ],
    },
    {
        "brand": "Peugeot",
        "vehicle_type": "CAR",
        "default_class": "HATCHBACK",
        "aliases": [],
        "models": [
            ("208", "HATCHBACK"),
            ("308", "HATCHBACK"),
            ("508", "SEDAN"),
            ("2008", "COMPACT_SUV"),
            ("3008", "COMPACT_SUV"),
            ("5008", "FULL_SUV"),
        ],
    },
    # ===========================
    # LUXURY & EXOTIC CAR BRANDS
    # ===========================
    {
        "brand": "BMW",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("1 Series", "LUXURY"),
            ("2 Series Gran Coupe", "LUXURY"),
            ("3 Series", "LUXURY"),
            ("3 Series Gran Limousine", "LUXURY"),
            ("5 Series", "LUXURY"),
            ("6 Series GT", "LUXURY"),
            ("7 Series", "LUXURY"),
            ("M2", "LUXURY"),
            ("M3", "LUXURY"),
            ("M4", "LUXURY"),
            ("M5", "LUXURY"),
            ("M8", "LUXURY"),
            ("Z4", "LUXURY"),
            ("X1", "LUXURY"),
            ("iX1", "LUXURY"),
            ("X3", "LUXURY"),
            ("X4", "LUXURY"),
            ("X5", "LUXURY"),
            ("X6", "LUXURY"),
            ("X7", "LUXURY"),
            ("XM", "LUXURY"),
            ("i4", "LUXURY"),
            ("i5", "LUXURY"),
            ("i7", "LUXURY"),
            ("iX", "LUXURY"),
        ],
    },
    {
        "brand": "Mercedes-Benz",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": ["mercedes", "benz", "merc", "amg", "maybach"],
        "models": [
            ("A-Class", "LUXURY"),
            ("A-Class Limousine", "LUXURY"),
            ("B-Class", "LUXURY"),
            ("C-Class", "LUXURY"),
            ("E-Class", "LUXURY"),
            ("S-Class", "LUXURY"),
            ("Maybach S-Class", "LUXURY"),
            ("CLA", "LUXURY"),
            ("CLS", "LUXURY"),
            ("GLA", "LUXURY"),
            ("GLB", "LUXURY"),
            ("GLC", "LUXURY"),
            ("GLE", "LUXURY"),
            ("GLS", "LUXURY"),
            ("Maybach GLS 600", "LUXURY"),
            ("G-Class", "LUXURY"),
            ("G-Wagon", "LUXURY"),
            ("EQA", "LUXURY"),
            ("EQB", "LUXURY"),
            ("EQE", "LUXURY"),
            ("EQS", "LUXURY"),
            ("AMG GT", "LUXURY"),
            ("SL 55 AMG", "LUXURY"),
        ],
    },
    {
        "brand": "Audi",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("A3", "LUXURY"),
            ("A4", "LUXURY"),
            ("A6", "LUXURY"),
            ("A8 L", "LUXURY"),
            ("Q2", "LUXURY"),
            ("Q3", "LUXURY"),
            ("Q5", "LUXURY"),
            ("Q7", "LUXURY"),
            ("Q8", "LUXURY"),
            ("Q8 e-tron", "LUXURY"),
            ("e-tron GT", "LUXURY"),
            ("RS5", "LUXURY"),
            ("RS7", "LUXURY"),
            ("RS Q8", "LUXURY"),
            ("TT", "LUXURY"),
            ("R8", "LUXURY"),
        ],
    },
    {
        "brand": "Land Rover",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": ["range rover"],
        "models": [
            ("Range Rover Evoque", "LUXURY"),
            ("Range Rover Velar", "LUXURY"),
            ("Range Rover Sport", "LUXURY"),
            ("Range Rover", "LUXURY"),
            ("Defender", "LUXURY"),
            ("Discovery", "LUXURY"),
            ("Discovery Sport", "LUXURY"),
            ("Freelander 2", "LUXURY"),
        ],
    },
    {
        "brand": "Volvo",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("S60", "LUXURY"),
            ("S90", "LUXURY"),
            ("V90 Cross Country", "LUXURY"),
            ("EX30", "LUXURY"),
            ("XC40", "LUXURY"),
            ("C40 Recharge", "LUXURY"),
            ("XC60", "LUXURY"),
            ("XC90", "LUXURY"),
        ],
    },
    {
        "brand": "Lexus",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("ES 300h", "LUXURY"),
            ("LS 500h", "LUXURY"),
            ("NX 350h", "LUXURY"),
            ("RX", "LUXURY"),
            ("LX", "LUXURY"),
            ("LM 350h", "LUXURY"),
        ],
    },
    {
        "brand": "Jaguar",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("XE", "LUXURY"),
            ("XF", "LUXURY"),
            ("XJ", "LUXURY"),
            ("E-Pace", "LUXURY"),
            ("F-Pace", "LUXURY"),
            ("I-Pace", "LUXURY"),
            ("F-Type", "LUXURY"),
        ],
    },
    {
        "brand": "Porsche",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("718 Cayman", "LUXURY"),
            ("718 Boxster", "LUXURY"),
            ("911 Carrera", "LUXURY"),
            ("911 GT3", "LUXURY"),
            ("Taycan", "LUXURY"),
            ("Panamera", "LUXURY"),
            ("Macan", "LUXURY"),
            ("Cayenne", "LUXURY"),
        ],
    },
    {
        "brand": "Mini",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": ["mini cooper"],
        "models": [
            ("Cooper 3-Door", "LUXURY"),
            ("Cooper SE", "LUXURY"),
            ("Cooper Convertible", "LUXURY"),
            ("Countryman", "LUXURY"),
            ("Clubman", "LUXURY"),
        ],
    },
    {
        "brand": "Tesla",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [
            ("Model 3", "LUXURY"),
            ("Model Y", "LUXURY"),
            ("Model S", "LUXURY"),
            ("Model X", "LUXURY"),
            ("Cybertruck", "LUXURY"),
        ],
    },
    {
        "brand": "Lamborghini",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("Huracan", "LUXURY"), ("Revuelto", "LUXURY"), ("Urus", "LUXURY"), ("Aventador", "LUXURY")],
    },
    {
        "brand": "Ferrari",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("Roma", "LUXURY"), ("296 GTB", "LUXURY"), ("SF90 Stradale", "LUXURY"), ("Purosangue", "LUXURY"), ("Portofino", "LUXURY")],
    },
    {
        "brand": "Rolls-Royce",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": ["rolls royce"],
        "models": [("Ghost", "LUXURY"), ("Phantom", "LUXURY"), ("Cullinan", "LUXURY"), ("Spectre", "LUXURY"), ("Wraith", "LUXURY")],
    },
    {
        "brand": "Bentley",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("Continental GT", "LUXURY"), ("Flying Spur", "LUXURY"), ("Bentayga", "LUXURY")],
    },
    {
        "brand": "Maserati",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("Ghibli", "LUXURY"), ("Quattroporte", "LUXURY"), ("Grecale", "LUXURY"), ("Levante", "LUXURY"), ("MC20", "LUXURY")],
    },
    {
        "brand": "Aston Martin",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("Vantage", "LUXURY"), ("DB11", "LUXURY"), ("DB12", "LUXURY"), ("DBX", "LUXURY")],
    },
    {
        "brand": "McLaren",
        "vehicle_type": "CAR",
        "default_class": "LUXURY",
        "aliases": [],
        "models": [("720S", "LUXURY"), ("750S", "LUXURY"), ("Artura", "LUXURY"), ("GT", "LUXURY")],
    },
    # ===========================
    # BIKES, SCOOTERS & SUPERBIKES
    # ===========================
    {
        "brand": "Royal Enfield",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["re", "enfield"],
        "models": [
            ("Classic 350", "BIKE"),
            ("Bullet 350", "BIKE"),
            ("Hunter 350", "BIKE"),
            ("Meteor 350", "BIKE"),
            ("Himalayan 411", "BIKE"),
            ("Himalayan 450", "BIKE"),
            ("Scram 411", "BIKE"),
            ("Guerrilla 450", "BIKE"),
            ("Thunderbird 350", "BIKE"),
            ("Interceptor 650", "SUPERBIKE"),
            ("Continental GT 650", "SUPERBIKE"),
            ("Super Meteor 650", "SUPERBIKE"),
            ("Shotgun 650", "SUPERBIKE"),
            ("Bear 650", "SUPERBIKE"),
            ("Classic 650", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Bajaj",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["bajaj auto"],
        "models": [
            ("Platina 100", "BIKE"),
            ("Platina 110", "BIKE"),
            ("CT 110X", "BIKE"),
            ("CT 125X", "BIKE"),
            ("Pulsar 125", "BIKE"),
            ("Pulsar NS125", "BIKE"),
            ("Pulsar 150", "BIKE"),
            ("Pulsar N150", "BIKE"),
            ("Pulsar N160", "BIKE"),
            ("Pulsar NS160", "BIKE"),
            ("Pulsar NS200", "BIKE"),
            ("Pulsar RS200", "BIKE"),
            ("Pulsar 220F", "BIKE"),
            ("Pulsar N250", "BIKE"),
            ("Pulsar F250", "BIKE"),
            ("Pulsar NS400Z", "BIKE"),
            ("Dominar 250", "BIKE"),
            ("Dominar 400", "BIKE"),
            ("Avenger Street 160", "BIKE"),
            ("Avenger Cruise 220", "BIKE"),
            ("Freedom 125", "BIKE"),
            ("Chetak EV", "BIKE"),
        ],
    },
    {
        "brand": "TVS",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["tvs motor"],
        "models": [
            ("XL100", "BIKE"),
            ("Sport", "BIKE"),
            ("Radeon", "BIKE"),
            ("Star City Plus", "BIKE"),
            ("Raider 125", "BIKE"),
            ("Apache RTR 160", "BIKE"),
            ("Apache RTR 160 4V", "BIKE"),
            ("Apache RTR 180", "BIKE"),
            ("Apache RTR 200 4V", "BIKE"),
            ("Apache RR 310", "BIKE"),
            ("Apache RTR 310", "BIKE"),
            ("Ronin", "BIKE"),
            ("Jupiter 110", "BIKE"),
            ("Jupiter 125", "BIKE"),
            ("Ntorq 125", "BIKE"),
            ("Scooty Pep+", "BIKE"),
            ("Scooty Zest 110", "BIKE"),
            ("iQube EV", "BIKE"),
        ],
    },
    {
        "brand": "Hero",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["hero motocorp"],
        "models": [
            ("Splendor Plus", "BIKE"),
            ("Super Splendor", "BIKE"),
            ("HF Deluxe", "BIKE"),
            ("Passion Plus", "BIKE"),
            ("Passion Xtec", "BIKE"),
            ("Glamour", "BIKE"),
            ("Xtreme 125R", "BIKE"),
            ("Xtreme 160R", "BIKE"),
            ("Xtreme 200S", "BIKE"),
            ("Karizma XMR", "BIKE"),
            ("XPulse 200 4V", "BIKE"),
            ("Mavrick 440", "BIKE"),
            ("Pleasure Plus", "BIKE"),
            ("Destini 125", "BIKE"),
            ("Xoom 110", "BIKE"),
            ("Maestro Edge 125", "BIKE"),
            ("Vida V1", "BIKE"),
        ],
    },
    {
        "brand": "Honda (2-Wheeler)",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["honda motorcycle", "honda two wheeler", "hmsi"],
        "models": [
            ("Activa 6G", "BIKE"),
            ("Activa 125", "BIKE"),
            ("Dio", "BIKE"),
            ("Dio 125", "BIKE"),
            ("Grazia 125", "BIKE"),
            ("Shine 100", "BIKE"),
            ("Shine 125", "BIKE"),
            ("SP 125", "BIKE"),
            ("SP 160", "BIKE"),
            ("Unicorn", "BIKE"),
            ("Hornet 2.0", "BIKE"),
            ("CB200X", "BIKE"),
            ("CB300F", "BIKE"),
            ("CB300R", "BIKE"),
            ("H'ness CB350", "BIKE"),
            ("CB350", "BIKE"),
            ("CB350RS", "BIKE"),
            ("NX500", "SUPERBIKE"),
            ("CBR650R", "SUPERBIKE"),
            ("CB650R", "SUPERBIKE"),
            ("XL750 Transalp", "SUPERBIKE"),
            ("CBR1000RR-R Fireblade", "SUPERBIKE"),
            ("Africa Twin", "SUPERBIKE"),
            ("Gold Wing", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Yamaha",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": [],
        "models": [
            ("FZ-Fi", "BIKE"),
            ("FZ-S Fi", "BIKE"),
            ("FZ-X", "BIKE"),
            ("FZ25", "BIKE"),
            ("MT-15", "BIKE"),
            ("R15 V4", "BIKE"),
            ("R15M", "BIKE"),
            ("R3", "BIKE"),
            ("MT-03", "BIKE"),
            ("Fascino 125", "BIKE"),
            ("RayZR 125", "BIKE"),
            ("Aerox 155", "BIKE"),
            ("RX100", "BIKE"),
            ("MT-07", "SUPERBIKE"),
            ("R7", "SUPERBIKE"),
            ("MT-09", "SUPERBIKE"),
            ("YZF-R1", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Suzuki (2-Wheeler)",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["suzuki motorcycle"],
        "models": [
            ("Access 125", "BIKE"),
            ("Burgman Street", "BIKE"),
            ("Avenis 125", "BIKE"),
            ("Gixxer 150", "BIKE"),
            ("Gixxer SF", "BIKE"),
            ("Gixxer 250", "BIKE"),
            ("Gixxer SF 250", "BIKE"),
            ("V-Strom SX", "BIKE"),
            ("GSX-8R", "SUPERBIKE"),
            ("V-Strom 800DE", "SUPERBIKE"),
            ("Katana", "SUPERBIKE"),
            ("Hayabusa", "SUPERBIKE"),
        ],
    },
    {
        "brand": "KTM",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": [],
        "models": [
            ("125 Duke", "BIKE"),
            ("200 Duke", "BIKE"),
            ("250 Duke", "BIKE"),
            ("390 Duke", "BIKE"),
            ("RC 125", "BIKE"),
            ("RC 200", "BIKE"),
            ("RC 390", "BIKE"),
            ("250 Adventure", "BIKE"),
            ("390 Adventure", "BIKE"),
            ("890 Duke R", "SUPERBIKE"),
            ("1390 Super Duke R", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Husqvarna",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": [],
        "models": [
            ("Vitpilen 250", "BIKE"),
            ("Svartpilen 250", "BIKE"),
            ("Svartpilen 401", "BIKE"),
        ],
    },
    {
        "brand": "Triumph",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": [],
        "models": [
            ("Speed 400", "BIKE"),
            ("Speed T4", "BIKE"),
            ("Scrambler 400 X", "BIKE"),
            ("Trident 660", "SUPERBIKE"),
            ("Daytona 660", "SUPERBIKE"),
            ("Tiger Sport 660", "SUPERBIKE"),
            ("Street Triple 765", "SUPERBIKE"),
            ("Tiger 900", "SUPERBIKE"),
            ("Tiger 1200", "SUPERBIKE"),
            ("Bonneville T100", "SUPERBIKE"),
            ("Bonneville T120", "SUPERBIKE"),
            ("Speed Twin 900", "SUPERBIKE"),
            ("Rocket 3", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Kawasaki",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": [],
        "models": [
            ("W175", "BIKE"),
            ("KLX 230", "BIKE"),
            ("Ninja 300", "BIKE"),
            ("Ninja 400", "BIKE"),
            ("Ninja 500", "BIKE"),
            ("Eliminator 450", "BIKE"),
            ("Ninja 650", "SUPERBIKE"),
            ("Z650", "SUPERBIKE"),
            ("Versys 650", "SUPERBIKE"),
            ("Vulcan S", "SUPERBIKE"),
            ("Ninja ZX-4RR", "SUPERBIKE"),
            ("Ninja ZX-6R", "SUPERBIKE"),
            ("Z900", "SUPERBIKE"),
            ("Ninja 1000SX", "SUPERBIKE"),
            ("Ninja ZX-10R", "SUPERBIKE"),
            ("Ninja H2", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Ducati",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": [],
        "models": [
            ("Scrambler Icon", "SUPERBIKE"),
            ("Monster", "SUPERBIKE"),
            ("Hypermotard 950", "SUPERBIKE"),
            ("SuperSport 950", "SUPERBIKE"),
            ("Multistrada V2", "SUPERBIKE"),
            ("Multistrada V4", "SUPERBIKE"),
            ("Panigale V2", "SUPERBIKE"),
            ("Panigale V4", "SUPERBIKE"),
            ("Streetfighter V4", "SUPERBIKE"),
            ("Diavel V4", "SUPERBIKE"),
        ],
    },
    {
        "brand": "BMW Motorrad",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": ["bmw bike", "bmw bikes"],
        "models": [
            ("G 310 R", "BIKE"),
            ("G 310 RR", "BIKE"),
            ("G 310 GS", "BIKE"),
            ("CE 04", "SUPERBIKE"),
            ("F 900 R", "SUPERBIKE"),
            ("F 900 GS", "SUPERBIKE"),
            ("R 1250 GS", "SUPERBIKE"),
            ("R 1300 GS", "SUPERBIKE"),
            ("S 1000 R", "SUPERBIKE"),
            ("S 1000 RR", "SUPERBIKE"),
            ("M 1000 RR", "SUPERBIKE"),
            ("R 18", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Harley-Davidson",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": ["harley", "hd"],
        "models": [
            ("X440", "BIKE"),
            ("Street 750", "SUPERBIKE"),
            ("Iron 883", "SUPERBIKE"),
            ("Nightster", "SUPERBIKE"),
            ("Sportster S", "SUPERBIKE"),
            ("Pan America 1250", "SUPERBIKE"),
            ("Fat Boy", "SUPERBIKE"),
            ("Heritage Classic", "SUPERBIKE"),
            ("Street Glide", "SUPERBIKE"),
            ("Road Glide", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Aprilia",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": [],
        "models": [
            ("SR 125", "BIKE"),
            ("SR 160", "BIKE"),
            ("SXR 160", "BIKE"),
            ("RS 457", "BIKE"),
            ("Tuono 457", "BIKE"),
            ("RS 660", "SUPERBIKE"),
            ("Tuono 660", "SUPERBIKE"),
            ("RSV4", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Vespa",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": [],
        "models": [
            ("ZX 125", "BIKE"),
            ("VXL 125", "BIKE"),
            ("SXL 125", "BIKE"),
            ("VXL 150", "BIKE"),
            ("SXL 150", "BIKE"),
            ("Elegante 150", "BIKE"),
        ],
    },
    {
        "brand": "Jawa / Yezdi / BSA",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["jawa", "yezdi", "bsa"],
        "models": [
            ("Jawa 42", "BIKE"),
            ("Jawa 350", "BIKE"),
            ("Jawa Perak", "BIKE"),
            ("Jawa 42 Bobber", "BIKE"),
            ("Jawa 42 FJ", "BIKE"),
            ("Yezdi Roadster", "BIKE"),
            ("Yezdi Scrambler", "BIKE"),
            ("Yezdi Adventure", "BIKE"),
            ("BSA Gold Star 650", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Benelli / Keeway",
        "vehicle_type": "BIKE",
        "default_class": "SUPERBIKE",
        "aliases": ["benelli", "keeway"],
        "models": [
            ("Imperiale 400", "BIKE"),
            ("Leoncino 500", "BIKE"),
            ("TRK 502", "SUPERBIKE"),
            ("TRK 502X", "SUPERBIKE"),
            ("502C", "SUPERBIKE"),
            ("TNT 600i", "SUPERBIKE"),
        ],
    },
    {
        "brand": "Ola Electric",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["ola"],
        "models": [
            ("S1 X", "BIKE"),
            ("S1 Air", "BIKE"),
            ("S1 Pro", "BIKE"),
            ("Roadster", "BIKE"),
        ],
    },
    {
        "brand": "Ather",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["ather energy"],
        "models": [
            ("450S", "BIKE"),
            ("450X", "BIKE"),
            ("450 Apex", "BIKE"),
            ("Rizta", "BIKE"),
        ],
    },
    {
        "brand": "Ultraviolette / Revolt",
        "vehicle_type": "BIKE",
        "default_class": "BIKE",
        "aliases": ["ultraviolette", "revolt", "river"],
        "models": [
            ("F77 Mach 2", "BIKE"),
            ("F99", "SUPERBIKE"),
            ("RV1", "BIKE"),
            ("RV400", "BIKE"),
            ("River Indie", "BIKE"),
        ],
    },
]

# Pre-computed fast lookup indexes
_BRAND_BY_KEY: dict[str, dict[str, Any]] = {}
for _entry in BRAND_CATALOG:
    _BRAND_BY_KEY[_entry["brand"].lower()] = _entry
    for _alias in _entry.get("aliases", []):
        _BRAND_BY_KEY[_alias.lower()] = _entry

LUXURY_KEYWORDS = {
    "bmw", "mercedes", "benz", "audi", "volvo", "lexus", "jaguar", "land rover",
    "range rover", "porsche", "mini", "rolls", "bentley", "lamborghini", "ferrari",
    "maserati", "aston martin", "mclaren", "tesla", "maybach", "cadillac", "lincoln",
    "genesis", "infiniti", "acura", "alfa romeo", "lucid", "lotus", "hummer",
}

BIKE_BRAND_KEYWORDS = {
    "royal enfield", "bajaj", "tvs", "hero", "yamaha", "ktm", "husqvarna",
    "triumph", "kawasaki", "ducati", "harley", "aprilia", "vespa", "jawa", "yezdi",
    "bsa", "benelli", "keeway", "ola", "ather", "ultraviolette", "revolt",
    "motorrad", "2-wheeler", "indian motorcycle", "mv agusta", "moto guzzi",
}

SUPERBIKE_KEYWORDS = {
    "panigale", "hayabusa", "fireblade", "gold wing", "rocket 3", "fat boy",
    "street glide", "road glide", "streetfighter", "multistrada", "diavel",
    "h2", "zx-10", "zx10", "zx-6", "zx6", "s1000rr", "s 1000 rr", "m 1000",
    "r1", "yzf-r1", "mt-09", "r1250", "r1300", "tiger 900", "tiger 1200",
    "street triple", "650", "750", "800", "900", "1000", "1100", "1200", "1250", "1300",
}

FULL_SUV_KEYWORDS = {
    "fortuner", "innova", "crysta", "hycross", "safari", "harrier", "scorpio",
    "xuv700", "xuv500", "hector", "gloster", "alcazar", "tucson", "santa fe",
    "ertiga", "xl6", "invicto", "carens", "meridian", "wrangler", "endeavour",
    "everest", "explorer", "tahoe", "suburban", "yukon", "expedition", "hilux",
    "pajero", "montero", "gurkha", "trailblazer", "captiva", "marazzo", "mu-x",
    "tiguan", "kodiaq", "trax", "v-cross", "pickup", "truck", "7 seater", "mpv", "muv",
}

COMPACT_SUV_KEYWORDS = {
    "creta", "seltos", "nexon", "brezza", "venue", "sonet", "syros", "punch",
    "exter", "fronx", "taisor", "hyryder", "grand vitara", "taigun", "kushaq",
    "kylaq", "astor", "zs ev", "windsor", "kiger", "magnite", "duster", "compass",
    "ecosport", "thar", "jimny", "bolero", "3xo", "xuv300", "xuv400", "curvv",
    "basalt", "elevate", "wr-v", "cx-5", "cx-3", "cx-30", "rav4", "rogue",
    "crossover", "compact suv",
}

SEDAN_KEYWORDS = {
    "city", "verna", "dzire", "ciaz", "amaze", "slavia", "virtus", "aura",
    "tigor", "civic", "accord", "camry", "corolla", "octavia", "vento", "rapid",
    "fiesta", "aspire", "cruze", "sunny", "elantra", "sonata", "etios", "yaris",
    "jetta", "linea", "seal", "mazda3", "mazda6", "sedan", "saloon", "coupe",
}

HATCHBACK_KEYWORDS = {
    "swift", "baleno", "i20", "i10", "nios", "alto", "wagonr", "celerio",
    "ignis", "s-presso", "tiago", "altroz", "polo", "kwid", "figo", "jazz",
    "brio", "glanza", "santro", "eon", "beat", "spark", "punto", "micra",
    "fabia", "comet", "dolphin", "c3", "ec3", "nano", "indica", "hatch",
}


def _find_brand_entry(brand_name: str) -> dict[str, Any] | None:
    clean = (brand_name or "").strip().lower()
    if not clean:
        return None
    if clean in _BRAND_BY_KEY:
        return _BRAND_BY_KEY[clean]
    for key, entry in _BRAND_BY_KEY.items():
        if key in clean or clean in key:
            return entry
    return None


@lru_cache(maxsize=256)
def fetch_nhtsa_brand_data(brand_name: str) -> dict[str, Any]:
    """
    Live lookup from NHTSA vPIC public API for global makes/models and vehicle types.
    Fails gracefully offline or on restricted networks.
    """
    clean = (brand_name or "").strip()
    if not clean:
        return {"models": [], "types": [], "fetched": False}

    encoded = urllib.parse.quote(clean)
    headers = {"User-Agent": "TNJ-AutoHub/1.0"}
    models: list[str] = []
    types: list[str] = []
    fetched = False

    try:
        req = urllib.request.Request(
            f"https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMake/{encoded}?format=json",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            models = sorted(
                {
                    item["Model_Name"].strip()
                    for item in payload.get("Results", [])
                    if item.get("Model_Name")
                }
            )
            fetched = True
    except Exception:
        pass

    try:
        req = urllib.request.Request(
            f"https://vpic.nhtsa.dot.gov/api/vehicles/GetVehicleTypesForMake/{encoded}?format=json",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            types = [
                item["VehicleTypeName"].strip()
                for item in payload.get("Results", [])
                if item.get("VehicleTypeName")
            ]
            fetched = True
    except Exception:
        pass

    return {"models": models, "types": types, "fetched": fetched}


def heuristic_classify(
    brand: str,
    model: str,
    nhtsa_types: list[str] | None = None,
) -> tuple[str, str]:
    """
    Infer (vehicle_class, vehicle_type) from brand tier, model keywords, and optional NHTSA vehicle types.
    """
    b = (brand or "").strip().lower()
    m = (model or "").strip().lower()
    combined = f"{b} {m}".strip()
    types_lower = " ".join(nhtsa_types or []).lower()

    is_bike = (
        any(kw in b for kw in BIKE_BRAND_KEYWORDS)
        or "motorcycle" in types_lower
        or "scooter" in m
        or "moped" in m
    )
    if is_bike:
        cc_match = re.search(r"\b(\d{3,4})\b", m)
        cc_num = int(cc_match.group(1)) if cc_match else 0
        if any(kw in combined for kw in SUPERBIKE_KEYWORDS) or cc_num >= 600:
            return Vehicle.VehicleClass.SUPERBIKE, "BIKE"
        return Vehicle.VehicleClass.BIKE, "BIKE"

    if any(kw in b for kw in LUXURY_KEYWORDS) or any(kw in combined for kw in ["maybach", "amg", "m sport"]):
        return Vehicle.VehicleClass.LUXURY, "CAR"

    if any(kw in m for kw in FULL_SUV_KEYWORDS) or "truck" in types_lower:
        return Vehicle.VehicleClass.FULL_SUV, "CAR"

    if any(kw in m for kw in COMPACT_SUV_KEYWORDS):
        return Vehicle.VehicleClass.COMPACT_SUV, "CAR"

    if any(kw in m for kw in SEDAN_KEYWORDS):
        return Vehicle.VehicleClass.SEDAN, "CAR"

    if any(kw in m for kw in HATCHBACK_KEYWORDS):
        return Vehicle.VehicleClass.HATCHBACK, "CAR"

    if "multipurpose passenger vehicle" in types_lower or "suv" in m:
        return Vehicle.VehicleClass.COMPACT_SUV, "CAR"

    return Vehicle.VehicleClass.HATCHBACK, "CAR"


def classify_vehicle(
    brand: str = "",
    model: str = "",
    make_model: str = "",
    fetch_live: bool = True,
) -> dict[str, Any]:
    """
    Resolve a vehicle's Brand & Model to its VehicleClass and specs.
    Order: Built-in India+Global Catalog -> Live NHTSA vPIC lookup -> Smart Heuristic.
    """
    clean_brand = (brand or "").strip()
    clean_model = (model or "").strip()

    if not clean_brand and make_model:
        raw_mm = make_model.strip()
        # Check if make_model starts with any known brand or alias
        raw_lower = raw_mm.lower()
        for key, entry in sorted(_BRAND_BY_KEY.items(), key=lambda x: len(x[0]), reverse=True):
            if raw_lower.startswith(key + " ") or raw_lower == key:
                clean_brand = entry["brand"]
                clean_model = raw_mm[len(key):].strip()
                break
        if not clean_brand:
            parts = raw_mm.split(" ", 1)
            clean_brand = parts[0]
            clean_model = parts[1] if len(parts) > 1 else ""

    brand_entry = _find_brand_entry(clean_brand)

    # Search across all models if user typed only model name (e.g., "Creta" or "Classic 350")
    if brand_entry is None and clean_brand and not clean_model:
        query_lower = clean_brand.lower()
        for entry in BRAND_CATALOG:
            for mod_name, mod_class in entry["models"]:
                if mod_name.lower() == query_lower:
                    return {
                        "brand": entry["brand"],
                        "model": mod_name,
                        "make_model": f"{entry['brand']} {mod_name}",
                        "vehicle_type": entry["vehicle_type"],
                        "vehicle_class": mod_class,
                        "vehicle_class_label": CLASS_LABELS.get(mod_class, mod_class),
                        "source": "CATALOG",
                        "confidence": "HIGH",
                    }

    if brand_entry is not None:
        canonical_brand = brand_entry["brand"]
        if clean_model:
            m_lower = clean_model.lower()
            # Exact match first
            for mod_name, mod_class in brand_entry["models"]:
                if mod_name.lower() == m_lower:
                    return {
                        "brand": canonical_brand,
                        "model": mod_name,
                        "make_model": f"{canonical_brand} {mod_name}",
                        "vehicle_type": brand_entry["vehicle_type"],
                        "vehicle_class": mod_class,
                        "vehicle_class_label": CLASS_LABELS.get(mod_class, mod_class),
                        "source": "CATALOG",
                        "confidence": "HIGH",
                    }
            # Partial substring match in local brand models
            for mod_name, mod_class in brand_entry["models"]:
                if m_lower in mod_name.lower() or mod_name.lower() in m_lower:
                    return {
                        "brand": canonical_brand,
                        "model": mod_name,
                        "make_model": f"{canonical_brand} {mod_name}",
                        "vehicle_type": brand_entry["vehicle_type"],
                        "vehicle_class": mod_class,
                        "vehicle_class_label": CLASS_LABELS.get(mod_class, mod_class),
                        "source": "CATALOG",
                        "confidence": "MEDIUM",
                    }

        # Brand known, model unlisted locally -> try live NHTSA if requested, then heuristic/default
        nhtsa_types: list[str] = []
        source = "HEURISTIC"
        if fetch_live:
            live = fetch_nhtsa_brand_data(canonical_brand.split(" (")[0])
            nhtsa_types = live.get("types", [])
            if live.get("fetched") and clean_model:
                for lm in live.get("models", []):
                    if lm.lower() == clean_model.lower():
                        clean_model = lm
                        source = "NHTSA_LIVE"
                        break

        if clean_model:
            v_class, v_type = heuristic_classify(canonical_brand, clean_model, nhtsa_types)
            # Respect known brand vehicle_type (e.g. Car vs Bike)
            if brand_entry["vehicle_type"] == "BIKE" and v_type != "BIKE":
                v_class = brand_entry["default_class"]
            return {
                "brand": canonical_brand,
                "model": clean_model,
                "make_model": f"{canonical_brand} {clean_model}".strip(),
                "vehicle_type": brand_entry["vehicle_type"],
                "vehicle_class": v_class,
                "vehicle_class_label": CLASS_LABELS.get(v_class, v_class),
                "source": source,
                "confidence": "MEDIUM",
            }

        default_cls = brand_entry["default_class"]
        return {
            "brand": canonical_brand,
            "model": "",
            "make_model": canonical_brand,
            "vehicle_type": brand_entry["vehicle_type"],
            "vehicle_class": default_cls,
            "vehicle_class_label": CLASS_LABELS.get(default_cls, default_cls),
            "source": "CATALOG",
            "confidence": "MEDIUM",
        }

    # Unknown brand -> fetch live NHTSA vPIC data if online + run smart classifier
    nhtsa_types = []
    source = "HEURISTIC"
    resolved_model = clean_model
    if fetch_live and clean_brand:
        live = fetch_nhtsa_brand_data(clean_brand)
        nhtsa_types = live.get("types", [])
        if live.get("fetched"):
            source = "NHTSA_LIVE"
            if clean_model:
                for lm in live.get("models", []):
                    if lm.lower() == clean_model.lower():
                        resolved_model = lm
                        break

    v_class, v_type = heuristic_classify(clean_brand, resolved_model, nhtsa_types)
    return {
        "brand": clean_brand,
        "model": resolved_model,
        "make_model": f"{clean_brand} {resolved_model}".strip(),
        "vehicle_type": v_type,
        "vehicle_class": v_class,
        "vehicle_class_label": CLASS_LABELS.get(v_class, v_class),
        "source": source,
        "confidence": "MEDIUM" if source == "NHTSA_LIVE" else "LOW",
    }


def get_catalog_payload(
    vehicle_type: str = "ALL",
    query: str = "",
    brand: str = "",
    fetch_live: bool = False,
) -> dict[str, Any]:
    """
    Return searchable Car/Bike brand & model catalog, or detailed models for one brand.
    """
    vt_filter = (vehicle_type or "ALL").upper()
    q = (query or "").strip().lower()

    if brand:
        brand_entry = _find_brand_entry(brand)
        models_map: dict[str, str] = {}
        canonical_brand = brand_entry["brand"] if brand_entry else brand.strip()
        v_type = brand_entry["vehicle_type"] if brand_entry else "CAR"

        if brand_entry:
            for mod_name, mod_class in brand_entry["models"]:
                models_map[mod_name] = mod_class

        live_fetched = False
        if fetch_live:
            live = fetch_nhtsa_brand_data(canonical_brand.split(" (")[0])
            live_fetched = live.get("fetched", False)
            nhtsa_types = live.get("types", [])
            if not brand_entry and "motorcycle" in " ".join(nhtsa_types).lower():
                v_type = "BIKE"
            existing_lower = {k.lower() for k in models_map}
            for lm in live.get("models", []):
                if lm.lower() not in existing_lower:
                    inferred_cls, _ = heuristic_classify(canonical_brand, lm, nhtsa_types)
                    models_map[lm] = inferred_cls
                    existing_lower.add(lm.lower())

        models_list = [
            {
                "name": name,
                "vehicle_class": cls,
                "vehicle_class_label": CLASS_LABELS.get(cls, cls),
            }
            for name, cls in models_map.items()
            if not q or q in name.lower()
        ]
        return {
            "brand": canonical_brand,
            "vehicle_type": v_type,
            "live_fetched": live_fetched,
            "models": models_list,
        }

    brands_out = []
    for entry in BRAND_CATALOG:
        if vt_filter in {"CAR", "BIKE"} and entry["vehicle_type"] != vt_filter:
            continue
        models_list = [
            {
                "name": mod_name,
                "vehicle_class": mod_class,
                "vehicle_class_label": CLASS_LABELS.get(mod_class, mod_class),
            }
            for mod_name, mod_class in entry["models"]
        ]
        if q:
            brand_matches = q in entry["brand"].lower() or any(
                q in a.lower() for a in entry.get("aliases", [])
            )
            matching_models = [m for m in models_list if q in m["name"].lower()]
            if not brand_matches and not matching_models:
                continue
            if not brand_matches:
                models_list = matching_models

        brands_out.append(
            {
                "brand": entry["brand"],
                "vehicle_type": entry["vehicle_type"],
                "default_class": entry["default_class"],
                "default_class_label": CLASS_LABELS.get(
                    entry["default_class"], entry["default_class"]
                ),
                "models": models_list,
            }
        )

    return {
        "vehicle_type": vt_filter,
        "brand_count": len(brands_out),
        "vehicle_classes": [
            {"value": code, "label": label} for code, label in Vehicle.VehicleClass.choices
        ],
        "brands": brands_out,
    }
