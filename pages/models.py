from django.db import models
from django.urls import reverse
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from django.utils.text import slugify
import uuid
from datetime import timedelta

from .dates_fr import date_fr, heure_fr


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
    
    
class CategorieRessource(models.Model):
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "catégorie de ressource"
        verbose_name_plural = "catégories de ressources"

    def __str__(self):
        return self.nom


class Ressource(models.Model):
    class Type(models.TextChoices):
        ARTICLE = "article", "Article"
        CONSEIL = "conseil", "Conseil"
        GUIDE = "guide", "Guide"
        OUTIL = "outil", "Outil OBNL"
        ACTUALITE = "actualite", "Actualité"

    titre = models.CharField(max_length=200)
    slug = models.SlugField(unique=True, max_length=220)
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.ARTICLE)
    categorie = models.ForeignKey(
        CategorieRessource, on_delete=models.PROTECT, related_name="ressources"
    )
    clientele = models.CharField(
        max_length=20, choices=Clientele.choices, default=Clientele.COMMUNE
    )
    resume = models.TextField(max_length=300, help_text="2 ou 3 phrases.")
    image = models.ImageField(upload_to="ressources/images/", blank=True)
    contenu = models.TextField(
        blank=True,
        help_text=(
            "Ligne vide entre les paragraphes. « ## Titre » pour un sous-titre, "
            "« - élément » pour une liste, « > texte » pour une citation."
        ),
    )
    fichier = models.FileField(
        upload_to="ressources/fichiers/",
        blank=True,
        validators=[FileExtensionValidator(["pdf", "xlsx", "docx"])],
        help_text="Document téléchargeable (PDF, Excel ou Word).",
    )
    nb_pages = models.PositiveSmallIntegerField("nombre de pages", null=True, blank=True)
    services = models.ManyToManyField(Service, blank=True, related_name="ressources")
    date_publication = models.DateField(default=timezone.now)
    publie = models.BooleanField("publié", default=True)

    class Meta:
        ordering = ["-date_publication", "-id"]

    def __str__(self):
        return self.titre

    def get_absolute_url(self):
        return reverse("ressource_detail", args=[self.slug])

    @property
    def minutes_lecture(self):
        mots = len(self.contenu.split())
        return max(1, round(mots / 200)) if mots else None

    @property
    def format_fichier(self):
        if not self.fichier:
            return ""
        ext = self.fichier.name.rsplit(".", 1)[-1].lower()
        return {"pdf": "PDF", "xlsx": "Excel", "docx": "Word"}.get(ext, ext.upper())

    @property
    def infos(self):
        """Texte affiché à droite dans la liste."""
        if self.fichier:
            detail = f"{self.nb_pages} pages" if self.nb_pages else "gratuit"
            return f"{self.format_fichier} · {detail}"
        if self.minutes_lecture:
            return f"{self.minutes_lecture} min de lecture"
        return ""

    def blocs(self):
        blocs, liste = [], None
        for ligne in self.contenu.splitlines():
            ligne = ligne.strip()
            if not ligne:
                liste = None
            elif ligne.startswith("## "):
                liste = None
                titre = ligne[3:].strip()
                blocs.append({"type": "titre", "texte": titre, "ancre": slugify(titre)})
            elif ligne.startswith("- "):
                if liste is None:
                    liste = {"type": "liste", "items": []}
                    blocs.append(liste)
                liste["items"].append(ligne[2:].strip())
            elif ligne.startswith("> "):
                liste = None
                blocs.append({"type": "citation", "texte": ligne[2:].strip()})
            else:
                liste = None
                blocs.append({"type": "paragraphe", "texte": ligne})
        return blocs
    
    
class DemandeContact(models.Model):
    class TypeOrganisation(models.TextChoices):
        PME = "PME", "PME"
        OBNL = "OBNL", "OBNL"
        AUTRE = "Autre", "Autre"

    class Secteur(models.TextChoices):
        COMMERCE = "commerce", "Commerce de détail"
        SERVICES = "services", "Services professionnels"
        MANUFACTURIER = "manufacturier", "Manufacturier"
        CONSTRUCTION = "construction", "Construction"
        SANTE = "sante", "Santé et services sociaux"
        RESTAURATION = "restauration", "Restauration et hébergement"
        COMMUNAUTAIRE = "communautaire", "Communautaire"
        CULTURE = "culture", "Culture et loisirs"
        EDUCATION = "education", "Éducation"
        AUTRE = "autre", "Autre"

    class Taille(models.TextChoices):
        T1 = "1-9", "1 à 9 employés"
        T2 = "10-49", "10 à 49 employés"
        T3 = "50-99", "50 à 99 employés"
        T4 = "100+", "100 employés et plus"

    class Moyen(models.TextChoices):
        COURRIEL = "courriel", "Courriel"
        TELEPHONE = "telephone", "Téléphone"
        VISIO = "visio", "Visioconférence"

    class Statut(models.TextChoices):
        NOUVELLE = "nouvelle", "Nouvelle"
        LUE = "lue", "Lue"
        REPONDUE = "repondue", "Répondue"
        FERMEE = "fermee", "Fermée"

    nom = models.CharField("nom et prénom", max_length=120)
    organisation = models.CharField("nom de l'organisation", max_length=150)
    courriel = models.EmailField("adresse courriel")
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    type_organisation = models.CharField(
        "type d'organisation", max_length=10, choices=TypeOrganisation.choices
    )
    secteur = models.CharField("secteur d'activité", max_length=20, choices=Secteur.choices, blank=True)
    taille = models.CharField("taille de l'organisation", max_length=10, choices=Taille.choices, blank=True)
    moyen_communication = models.CharField(
        "moyen de communication préféré", max_length=10, choices=Moyen.choices, blank=True
    )
    objet = models.CharField("objet de la demande", max_length=200)
    description = models.TextField("description du besoin", max_length=3000)

    consentement_le = models.DateTimeField("consentement donné le")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.NOUVELLE)
    note_interne = models.TextField(blank=True)
    cree_le = models.DateTimeField("reçue le", auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "demande de contact"
        verbose_name_plural = "demandes de contact"

    def __str__(self):
        return f"{self.numero} · {self.organisation}"

    @property
    def numero(self):
        annee = self.cree_le.year if self.cree_le else timezone.now().year
        return f"C-{annee}-{self.pk:03d}"
    
    
class Disponibilite(models.Model):
    class Jour(models.IntegerChoices):
        LUNDI = 0, "Lundi"
        MARDI = 1, "Mardi"
        MERCREDI = 2, "Mercredi"
        JEUDI = 3, "Jeudi"
        VENDREDI = 4, "Vendredi"
        SAMEDI = 5, "Samedi"
        DIMANCHE = 6, "Dimanche"

    jour_semaine = models.PositiveSmallIntegerField("jour", choices=Jour.choices)
    heure_debut = models.TimeField("de")
    heure_fin = models.TimeField("à")
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["jour_semaine", "heure_debut"]
        verbose_name = "disponibilité"
        verbose_name_plural = "disponibilités"

    def __str__(self):
        return f"{self.get_jour_semaine_display()} {self.heure_debut:%H:%M}–{self.heure_fin:%H:%M}"

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.heure_debut and self.heure_fin and self.heure_fin <= self.heure_debut:
            raise ValidationError("L'heure de fin doit être après l'heure de début.")


class JourFerme(models.Model):
    date = models.DateField(unique=True)
    motif = models.CharField(max_length=120, blank=True, help_text="Ex. : vacances, jour férié")

    class Meta:
        ordering = ["date"]
        verbose_name = "jour fermé"
        verbose_name_plural = "jours fermés"

    def __str__(self):
        return f"{self.date:%Y-%m-%d} {self.motif}".strip()


class RendezVous(models.Model):
    class TypeOrganisation(models.TextChoices):
        PME = "PME", "PME"
        OBNL = "OBNL", "OBNL"

    class Mode(models.TextChoices):
        VISIO = "visio", "Visioconférence"
        TELEPHONE = "telephone", "Téléphone"

    class Statut(models.TextChoices):
        CONFIRME = "confirme", "Confirmé"
        TERMINE = "termine", "Terminé"
        ANNULE = "annule", "Annulé"

    DUREE = timedelta(minutes=30)

    debut = models.DateTimeField("date et heure")
    nom = models.CharField("prénom et nom", max_length=120)
    organisation = models.CharField(max_length=150)
    courriel = models.EmailField()
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    type_organisation = models.CharField(
        "type d'organisation", max_length=10,
        choices=TypeOrganisation.choices, default=TypeOrganisation.PME,
    )
    mode = models.CharField(
        "mode de rencontre", max_length=10, choices=Mode.choices, default=Mode.VISIO
    )
    besoin = models.TextField("décrivez brièvement votre besoin", max_length=2000, blank=True)

    consentement_le = models.DateTimeField("consentement donné le")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.CONFIRME)
    lien_visio = models.URLField("lien de visioconférence", blank=True)
    note_interne = models.TextField(blank=True)
    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    cree_le = models.DateTimeField("réservé le", auto_now_add=True)

    class Meta:
        ordering = ["-debut"]
        verbose_name = "rendez-vous"
        verbose_name_plural = "rendez-vous"
        constraints = [
            # Un seul rendez-vous confirmé par plage horaire
            models.UniqueConstraint(
                fields=["debut"],
                condition=models.Q(statut="confirme"),
                name="rendezvous_plage_unique",
            ),
        ]

    def __str__(self):
        return f"{self.numero} · {self.organisation}"

    @property
    def numero(self):
        annee = self.cree_le.year if self.cree_le else timezone.now().year
        return f"R-{annee}-{self.pk:03d}"

    @property
    def quand(self):
        debut = timezone.localtime(self.debut)
        return f"{date_fr(debut.date()).capitalize()} à {heure_fr(debut)}"