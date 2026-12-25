JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def heure_fr(dt):
    return f"{dt.hour} h {dt.minute:02d}"


def date_fr(d, avec_jour=True):
    texte = f"{d.day} {MOIS[d.month - 1]}"
    return f"{JOURS[d.weekday()]} {texte}" if avec_jour else texte


def mois_fr(annee, mois):
    return f"{MOIS[mois - 1].capitalize()} {annee}"