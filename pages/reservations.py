from collections import defaultdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import Disponibilite, JourFerme, Parametres, RendezVous

FUSEAU = ZoneInfo("America/Toronto")
DUREE = RendezVous.DUREE


def horizon_jours():
    return Parametres.charger().horizon_jours


class Agenda:
    def __init__(self, debut, fin):
        parametres = Parametres.charger()
        self.maintenant = timezone.now()
        self.aujourd_hui = timezone.localdate()
        self.delai = timedelta(hours=parametres.delai_minimum_heures)
        self.limite = self.aujourd_hui + timedelta(days=parametres.horizon_jours)

        self.regles = defaultdict(list)
        for d in Disponibilite.objects.filter(actif=True):
            self.regles[d.jour_semaine].append((d.heure_debut, d.heure_fin))

        self.fermes = set(
            JourFerme.objects.filter(date__range=(debut, fin)).values_list("date", flat=True)
        )
        borne_debut = datetime.combine(debut, time.min, tzinfo=FUSEAU)
        borne_fin = datetime.combine(fin + timedelta(days=1), time.min, tzinfo=FUSEAU)
        self.pris = set(
            RendezVous.objects.filter(
                statut=RendezVous.Statut.CONFIRME,
                debut__gte=borne_debut,
                debut__lt=borne_fin,
            ).values_list("debut", flat=True)
        )

    def creneaux(self, jour):
        if jour < self.aujourd_hui or jour > self.limite or jour in self.fermes:
            return []
        resultats = set()
        for h_debut, h_fin in self.regles.get(jour.weekday(), []):
            t = datetime.combine(jour, h_debut, tzinfo=FUSEAU)
            fin = datetime.combine(jour, h_fin, tzinfo=FUSEAU)
            while t + DUREE <= fin:
                if t >= self.maintenant + self.delai and t not in self.pris:
                    resultats.add(t)
                t += DUREE
        return sorted(resultats)