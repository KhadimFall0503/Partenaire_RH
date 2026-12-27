from django.db import models
from django.urls import reverse
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from django.utils.text import slugify
import uuid
from datetime import timedelta
from django.conf import settings
from django.core.files.storage import FileSystemStorage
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

    consentement_le = models.DateTimeField(
        "consentement donné en ligne le", null=True, blank=True,
        help_text="Rempli automatiquement lors d'une réservation sur le site.",
    )
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.CONFIRME)
    lien_visio = models.URLField("lien de visioconférence", blank=True)
    note_interne = models.TextField(blank=True)
    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    plage_reservee = models.DateTimeField(null=True, blank=True, unique=True, editable=False)
    cree_le = models.DateTimeField("réservé le", auto_now_add=True)

    class Meta:
        ordering = ["-debut"]
        verbose_name = "rendez-vous"
        verbose_name_plural = "rendez-vous"

    def __str__(self):
        return f"{self.numero} · {self.organisation}"
    
    def save(self, *args, **kwargs):
        self.plage_reservee = self.debut if self.statut == self.Statut.CONFIRME else None
        champs = kwargs.get("update_fields")
        if champs is not None and ("statut" in champs or "debut" in champs):
            kwargs["update_fields"] = set(champs) | {"plage_reservee"}
        super().save(*args, **kwargs)

    @property
    def numero(self):
        annee = self.cree_le.year if self.cree_le else timezone.now().year
        return f"R-{annee}-{self.pk:03d}"

    @property
    def quand(self):
        debut = timezone.localtime(self.debut)
        return f"{date_fr(debut.date()).capitalize()} à {heure_fr(debut)}"
    
    
class Diagnostic(models.Model):
    class Besoin(models.TextChoices):
        RECRUTEMENT = "recrutement", "Recrutement et intégration"
        ADMINISTRATION = "administration", "Gestion administrative du personnel"
        STRUCTURATION = "structuration", "Structuration des pratiques RH"
        OPERATIONS = "operations", "Organisation des opérations"
        GOUVERNANCE = "gouvernance", "Gestion de projets et gouvernance (OBNL)"
        MENSUEL = "mensuel", "Accompagnement RH mensuel"
        INCONNU = "inconnu", "Je ne sais pas encore"

    class Taille(models.TextChoices):
        T1 = "1-9", "1 à 9 personnes"
        T2 = "10-49", "10 à 49 personnes"
        T3 = "50-99", "50 à 99 personnes"
        T4 = "100+", "100 personnes et plus"

    class Intervention(models.TextChoices):
        PONCTUEL = "ponctuel", "Un besoin ponctuel"
        PROJET = "projet", "Un projet précis"
        REGULIER = "regulier", "Un accompagnement régulier"
        INCONNU = "inconnu", "Je ne sais pas encore"

    class Echeance(models.TextChoices):
        URGENT = "urgent", "Dès que possible"
        TROIS_MOIS = "3mois", "D'ici 3 mois"
        PLUS_TARD = "plus_tard", "Dans plus de 3 mois"
        INFO = "info", "Je m'informe pour l'instant"

    class Statut(models.TextChoices):
        NON_LU = "non_lu", "Non lu"
        LU = "lu", "Lu"

    type_organisation = models.CharField(
        "type d'organisation",
        max_length=20,
        choices=[(Clientele.PME, "PME"), (Clientele.OBNL, "OBNL")],
    )
    besoin = models.CharField("principal besoin", max_length=20, choices=Besoin.choices)
    taille = models.CharField("taille", max_length=10, choices=Taille.choices)
    intervention = models.CharField("type d'intervention", max_length=10, choices=Intervention.choices)
    echeance = models.CharField("échéance", max_length=10, choices=Echeance.choices)

    services = models.ManyToManyField(
        Service, blank=True, related_name="diagnostics", verbose_name="services recommandés"
    )
    type_forfait = models.ForeignKey(
        TypeForfait, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="formule suggérée"
    )
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.NON_LU)
    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    cree_le = models.DateTimeField("complété le", auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "diagnostic"
        verbose_name_plural = "diagnostics"

    def __str__(self):
        return f"Diagnostic {self.pk} · {self.resume}"

    @property
    def resume(self):
        return (
            f"{self.get_type_organisation_display()} · "
            f"{self.get_besoin_display()} · "
            f"{self.get_intervention_display()}"
        )
        
def stockage_prive():
    return FileSystemStorage(location=settings.BASE_DIR / "prive")


def chemin_piece_jointe(instance, nom_fichier):
    extension = nom_fichier.rsplit(".", 1)[-1].lower()
    return f"soumissions/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{extension}"


class DemandeSoumission(models.Model):
    class TypeOrganisation(models.TextChoices):
        PME = "PME", "PME"
        OBNL = "OBNL", "OBNL"

    class Intervention(models.TextChoices):
        PONCTUELLE = "ponctuelle", "Ponctuelle"
        PROJET = "projet", "Projet"
        MENSUEL = "mensuel", "Accompagnement mensuel"

    class Budget(models.TextChoices):
        MOINS_5000 = "moins_5000", "Moins de 5 000 $"
        DE_5000_A_10000 = "5000_10000", "5 000 $ à 10 000 $"
        DE_10000_A_25000 = "10000_25000", "10 000 $ à 25 000 $"
        PLUS_25000 = "plus_25000", "Plus de 25 000 $"
        INCONNU = "inconnu", "Je ne sais pas encore"

    class Statut(models.TextChoices):
        NOUVELLE = "nouvelle", "Nouvelle"
        ANALYSE = "analyse", "En analyse"
        PROPOSITION = "proposition", "Proposition envoyée"
        ACCEPTEE = "acceptee", "Acceptée"
        REFUSEE = "refusee", "Refusée"

    nom = models.CharField("nom et prénom du demandeur", max_length=120)
    organisation = models.CharField("nom de l'organisation", max_length=150)
    courriel = models.EmailField()
    telephone = models.CharField("téléphone", max_length=30)
    type_organisation = models.CharField(
        "type d'organisation", max_length=10,
        choices=TypeOrganisation.choices, default=TypeOrganisation.PME,
    )
    nb_personnes = models.PositiveIntegerField("nombre d'employés ou de bénévoles")

    service = models.ForeignKey(
        Service, null=True, on_delete=models.SET_NULL,
        related_name="soumissions", verbose_name="service recherché",
    )
    echeancier = models.CharField("échéancier souhaité", max_length=120, blank=True)
    intervention = models.CharField(
        "type d'intervention souhaité", max_length=12,
        choices=Intervention.choices, default=Intervention.PROJET,
    )
    description = models.TextField("description détaillée du mandat", max_length=5000)
    budget = models.CharField("budget estimatif", max_length=15, choices=Budget.choices, blank=True)
    fichier = models.FileField(
        "document pertinent", upload_to=chemin_piece_jointe, storage=stockage_prive, blank=True,
        validators=[FileExtensionValidator(["pdf", "doc", "docx", "xls", "xlsx"])],
    )
    nom_fichier = models.CharField("nom du fichier", max_length=255, blank=True)

    consentement_le = models.DateTimeField("consentement donné le")
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.NOUVELLE)
    note_interne = models.TextField(blank=True)
    cree_le = models.DateTimeField("reçue le", auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "demande de soumission"
        verbose_name_plural = "demandes de soumission"

    def __str__(self):
        return f"{self.numero} · {self.organisation}"

    @property
    def numero(self):
        annee = self.cree_le.year if self.cree_le else timezone.now().year
        return f"S-{annee}-{self.pk:03d}"


class HistoriqueSoumission(models.Model):
    soumission = models.ForeignKey(DemandeSoumission, on_delete=models.CASCADE, related_name="historique")
    statut = models.CharField(max_length=12, choices=DemandeSoumission.Statut.choices)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-le"]
        verbose_name = "changement de statut"
        verbose_name_plural = "historique"

    def __str__(self):
        auteur = self.par.get_full_name() or self.par.username if self.par else "Système"
        return f"{self.get_statut_display()} par {auteur}"
    
class Page(models.Model):
    titre = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    contenu = models.TextField(
        help_text="Ligne vide entre les paragraphes. « ## Titre » pour un sous-titre, « - élément » pour une liste."
    )
    publie = models.BooleanField("publiée", default=True)
    mis_a_jour = models.DateTimeField("mise à jour", auto_now=True)

    class Meta:
        ordering = ["titre"]
        verbose_name = "page"
        verbose_name_plural = "pages"

    def __str__(self):
        return self.titre

    def get_absolute_url(self):
        return reverse("page", args=[self.slug])

    blocs = Ressource.blocs


class Parametres(models.Model):
    nom_entreprise = models.CharField("nom de l'entreprise", max_length=150, default="Partenaire RH et opérations")
    courriel_public = models.EmailField("courriel affiché sur le site", blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    region = models.CharField("région desservie", max_length=120, default="Tout le Québec")
    courriel_notifications = models.EmailField(
        "courriel des notifications", blank=True,
        help_text="Reçoit les avis de demandes, soumissions, rendez-vous et diagnostics.",
    )
    responsable_rp = models.CharField(
        "responsable de la protection des renseignements personnels", max_length=150, blank=True
    )
    delai_minimum_heures = models.PositiveSmallIntegerField(
        "délai minimum avant un rendez-vous (heures)", default=12
    )
    horizon_jours = models.PositiveSmallIntegerField("réservation possible jusqu'à (jours)", default=60)
    linkedin = models.URLField(blank=True)
    facebook = models.URLField(blank=True)

    class Meta:
        verbose_name = "paramètres du site"
        verbose_name_plural = "paramètres du site"

    def __str__(self):
        return "Paramètres du site"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def charger(cls):
        parametres, _ = cls.objects.get_or_create(pk=1)
        return parametres
    
    
class AbonneInfolettre(models.Model):
    courriel = models.EmailField(unique=True)
    actif = models.BooleanField("inscription confirmée", default=False)
    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    consentement_le = models.DateTimeField("demande d'inscription le")
    confirme_le = models.DateTimeField("confirmé le", null=True, blank=True)
    desabonne_le = models.DateTimeField("désabonné le", null=True, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "abonné à l'infolettre"
        verbose_name_plural = "abonnés à l'infolettre"

    def __str__(self):
        return self.courriel