"""Red-cell ABO/Rh compatibility: which donor groups each recipient can receive."""

BLOOD_GROUPS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")

CAN_RECEIVE_FROM = {
    "O-":  {"O-"},
    "O+":  {"O-", "O+"},
    "A-":  {"O-", "A-"},
    "A+":  {"O-", "O+", "A-", "A+"},
    "B-":  {"O-", "B-"},
    "B+":  {"O-", "O+", "B-", "B+"},
    "AB-": {"O-", "A-", "B-", "AB-"},
    "AB+": set(BLOOD_GROUPS),
}


def is_compatible(donor_group: str, recipient_group: str) -> bool:
    """True if red cells of donor_group can be given to recipient_group."""
    return donor_group in CAN_RECEIVE_FROM[recipient_group]
