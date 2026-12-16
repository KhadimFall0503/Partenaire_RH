from django.db import models
from django.urls import reverse


class Clientele(models.TextChoices):
    PME = "PME", "PME"
    OBNL = "OBNL", "OBNL"
    COMMUNE = "COMMUNE", "PME et OBNL"


class CategorieService(models.Model):
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description_courte = models.CharField(max_length=200, blank=True)
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "catégorie de services"
        verbose_name_plural = "catégories de services"

    def __str__(self):
        return self.nom

    def services_actifs(self):
        return self.services.filter(actif=True)


class Service(models.Model):
    categorie = models.ForeignKey(CategorieService, on_delete=models.PROTECT, related_name="services")
    nom = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    problematique = models.TextField(blank=True, help_text="Problème auquel le service répond.")
    description = models.TextField(blank=True)
    clientele = models.CharField(max_length=10, choices=Clientele.choices, default=Clientele.COMMUNE)
    prestations = models.TextField(blank=True, help_text="Une prestation par ligne.")
    livrables = models.TextField(blank=True, help_text="Un livrable par ligne.")
    modalite = models.CharField("modalité d'intervention", max_length=150, blank=True)
    duree_indicative = models.CharField(max_length=100, blank=True)
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["categorie__ordre", "ordre", "nom"]

    def __str__(self):
        return self.nom

    def liste_prestations(self):
        return [ligne.strip() for ligne in self.prestations.splitlines() if ligne.strip()]

    def liste_livrables(self):
        return [ligne.strip() for ligne in self.livrables.splitlines() if ligne.strip()]
    
    def get_absolute_url(self):
        return reverse("service_detail", args=[self.slug])


class TypeForfait(models.Model):
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.CharField(max_length=200, blank=True)
    mis_en_avant = models.BooleanField(default=False, help_text="Affiche l'étiquette « Le plus choisi ».")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre"]
        verbose_name = "type de forfait"
        verbose_name_plural = "types de forfaits"

    def __str__(self):
        return self.nom


class Forfait(models.Model):
    type = models.ForeignKey(TypeForfait, on_delete=models.PROTECT, related_name="forfaits")
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    prix = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                               help_text="Laisser vide pour afficher « Sur soumission ».")
    heures_par_mois = models.PositiveSmallIntegerField(null=True, blank=True)
    suivi_prioritaire = models.BooleanField(default=False)
    prestations = models.TextField(blank=True, help_text="Une prestation par ligne.")
    services = models.ManyToManyField(Service, blank=True, related_name="forfaits")
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["type__ordre", "ordre"]

    def __str__(self):
        return self.nom

    @property
    def est_sur_soumission(self):
        return self.prix is None

    def afficher_prix(self):
        return "Sur soumission" if self.est_sur_soumission else f"{self.prix:.2f} $"

    def liste_prestations(self):
        return [ligne.strip() for ligne in self.prestations.splitlines() if ligne.strip()]
    
    
class Problematique(models.Model):
    libelle = models.CharField("libellé", max_length=150)
    clientele = models.CharField(
        max_length=10,
        choices=[(Clientele.PME, "PME"), (Clientele.OBNL, "OBNL")],
    )
    description = models.CharField(max_length=250, blank=True)
    services = models.ManyToManyField(Service, blank=True, related_name="problematiques",
                                      help_text="Services vers lesquels orienter le visiteur.")
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["clientele", "ordre"]
        verbose_name = "problématique"
        verbose_name_plural = "problématiques"

    def __str__(self):
        return f"{self.libelle} ({self.clientele})"