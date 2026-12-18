"""Frozen pit-loss model for green, SC and VSC conditions."""

# SC: between Brazil (1.43, n=48, wet) and Singapore (1.62, n=3)
# VSC: Singapore only (n=10)
K = {"SC": 1.50, "VSC": 1.38}

# race: (pit lane seconds, on-track seconds for the same stretch)
TRACK = {
    "2024_bahrain": (24.7, 5.0),   "2023_monza": (24.6, 4.8),
    "2023_abudhabi": (21.8, 5.2),  "2024_spain": (22.7, 4.7),
    "2023_singapore": (29.9, 6.1), "2024_monaco": (24.2, 8.1),
    "2024_brazil": (25.3, 6.4),    "2024_britain": (28.4, 12.6),
    "2023_japan": (23.5, 5.4), "2023_austria": (21.9, 4.4), "2024_imola": (30.2, 6.6),
    "2025_austin": (25.1, 5.9), "2023_hungary": (22.1, 4.9), "2025_brazil": (23.4, 5.6),
    "2024_austin": (24.4, 5.8), "2025_canada": (18.2, 6.1),
}


def pit_loss(race, status, green_loss):
    """Seconds lost by pitting. status is GREEN, SC or VSC."""
    if status == "GREEN":
        return green_loss
    lane, track_seg = TRACK[race]
    return min(green_loss, lane - K[status] * track_seg)


if __name__ == "__main__":
    for race, (lane, seg) in TRACK.items():
        print(f"{race:16s} SC={lane - K['SC'] * seg:5.1f}  "
              f"VSC={lane - K['VSC'] * seg:5.1f}")