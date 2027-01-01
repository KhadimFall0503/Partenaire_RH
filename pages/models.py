import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .dates_fr import date_fr, heure_fr


class Clientele(models.TextChoices):
    PME = "PME", "PME"
    OBNL = "OBNL", "OBNL"
    COMMUNE = "COMMUNE", "PME et OBNL"


# =============================================================================
# Stockage privé : dossier « prive/ », jamais servi directement sur le Web.
# Pièces jointes des soumissions (via l'admin) et fichiers vendus (via un lien d'achat).
# =============================================================================

def stockage_prive():
    return FileSystemStorage(location=settings.BASE_DIR / "prive")


def chemin_piece_jointe(instance, nom_fichier):
    # Nom aléatoire sur le disque : le nom d'origine est conservé dans « nom_fichier »
    extension = nom_fichier.rsplit(".", 1)[-1].lower()
    return f"soumissions/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{extension}"


def chemin_fichier_vendu(instance, nom_fichier):
    extension = nom_fichier.rsplit(".", 1)[-1].lower()
    return f"ressources/{uuid.uuid4().hex}.{extension}"


def format_montant(montant):
    """Format québécois : 1 234,50 $."""
    return f"{montant:,.2f}".replace(",", " ").replace(".", ",") + " $"


# =============================================================================
# Catalogue : services, forfaits et problématiques
# =============================================================================

class CategorieService(models.Model):
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description_courte = models.CharField(
        max_length=200, blank=True, help_text="Affichée sur l'accueil, sous « Comment je peux vous aider »."
    )
    image = models.ImageField(
        upload_to="categories/", blank=True,
        help_text="Affichée sur la carte de l'accueil. Format paysage conseillé (1200 × 800 px).",
    )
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
    image = models.ImageField(
        upload_to="services/", blank=True,
        help_text="Format paysage conseillé (1200 × 800 px). JPG ou PNG.",
    )
    texte_image = models.CharField(
        "texte alternatif de l'image", max_length=150, blank=True,
        help_text="Décrit l'image pour les lecteurs d'écran. Laisser vide pour utiliser le nom du service.",
    )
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

    def get_absolute_url(self):
        return reverse("service_detail", args=[self.slug])

    @property
    def alt_image(self):
        return self.texte_image or self.nom

    def liste_prestations(self):
        return [ligne.strip() for ligne in self.prestations.splitlines() if ligne.strip()]

    def liste_livrables(self):
        return [ligne.strip() for ligne in self.livrables.splitlines() if ligne.strip()]


class TypeForfait(models.Model):
    nom = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.CharField(max_length=200, blank=True)
    mis_en_avant = models.BooleanField(
        "onglet par défaut", default=False,
        help_text="Onglet ouvert à l'arrivée sur la page Forfaits.",
    )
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
    prix = models.DecimalField(
        "prix de départ", max_digits=8, decimal_places=2, null=True, blank=True,
        help_text="Affiché « À partir de X $ ». Laisser vide pour « Sur soumission ».",
    )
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
        if self.est_sur_soumission:
            return "Sur soumission"
        montant = f"{self.prix:,.0f}".replace(",", " ")
        return f"À partir de {montant} $"

    def liste_prestations(self):
        return [ligne.strip() for ligne in self.prestations.splitlines() if ligne.strip()]


class Problematique(models.Model):
    libelle = models.CharField("libellé", max_length=150)
    clientele = models.CharField(max_length=10, choices=[(Clientele.PME, "PME"), (Clientele.OBNL, "OBNL")])
    description = models.CharField(max_length=250, blank=True)
    services = models.ManyToManyField(
        Service, blank=True, related_name="problematiques",
        help_text="Services vers lesquels orienter le visiteur.",
    )
    ordre = models.PositiveSmallIntegerField(default=0)
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["clientele", "ordre"]
        verbose_name = "problématique"
        verbose_name_plural = "problématiques"

    def __str__(self):
        return f"{self.libelle} ({self.clientele})"


# =============================================================================
# Contenu : ressources et pages éditables
# =============================================================================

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
    categorie = models.ForeignKey(CategorieRessource, on_delete=models.PROTECT, related_name="ressources")
    clientele = models.CharField(max_length=20, choices=Clientele.choices, default=Clientele.COMMUNE)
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
        "fichier gratuit",
        upload_to="ressources/fichiers/",
        blank=True,
        validators=[FileExtensionValidator(["pdf", "xlsx", "docx"])],
        help_text="Document téléchargeable librement (PDF, Excel ou Word).",
    )

    # Vente : le fichier vendu est stocké hors du Web et envoyé seulement après paiement confirmé
    est_payante = models.BooleanField("ressource payante", default=False)
    prix = models.DecimalField(
        "prix (avant taxes)", max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("1.00"))],
    )
    fichier_vendu = models.FileField(
        "fichier vendu", upload_to=chemin_fichier_vendu, storage=stockage_prive, blank=True,
        validators=[FileExtensionValidator(["pdf", "xlsx", "docx"])],
        help_text="Envoyé à l'acheteur par un lien personnel, après paiement.",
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

    def clean(self):
        if not self.est_payante:
            return
        erreurs = {}
        if not self.prix:
            erreurs["prix"] = "Indiquez le prix de la ressource payante."
        if not self.fichier_vendu:
            erreurs["fichier_vendu"] = "Ajoutez le fichier à vendre."
        if self.fichier:
            erreurs["fichier"] = "Une ressource payante ne doit pas avoir de fichier gratuit."
        if erreurs:
            raise ValidationError(erreurs)

    @property
    def document(self):
        return self.fichier_vendu if self.est_payante else self.fichier

    @property
    def prix_en_cents(self):
        return int(self.prix * 100) if self.prix else 0

    def afficher_prix(self):
        return format_montant(self.prix) if self.est_payante and self.prix else "Gratuit"

    @property
    def minutes_lecture(self):
        mots = len(self.contenu.split())
        return max(1, round(mots / 200)) if mots else None

    @property
    def format_fichier(self):
        if not self.document:
            return ""
        extension = self.document.name.rsplit(".", 1)[-1].lower()
        return {"pdf": "PDF", "xlsx": "Excel", "docx": "Word"}.get(extension, extension.upper())

    @property
    def infos(self):
        if self.document:
            details = [self.format_fichier]
            if self.nb_pages:
                details.append(f"{self.nb_pages} pages")
            details.append(self.afficher_prix())
            return " · ".join(details)
        if self.minutes_lecture:
            return f"{self.minutes_lecture} min de lecture"
        return ""

    def blocs(self):
        """Découpe le contenu saisi dans l'admin en titres, paragraphes, listes et citations."""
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


# =============================================================================
# Ventes : achats de ressources payées par Stripe Checkout
# =============================================================================

class Achat(models.Model):
    """
    Créé « en attente » à l'ouverture du paiement Stripe, puis marqué « payé »
    uniquement par le webhook Stripe. Aucune donnée de carte n'est conservée.
    """

    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente de paiement"
        PAYE = "paye", "Payé"
        ECHOUE = "echoue", "Abandonné ou échoué"
        REMBOURSE = "rembourse", "Remboursé"

    DUREE_LIEN = timedelta(days=7)
    TELECHARGEMENTS_MAX = 5

    ressource = models.ForeignKey(Ressource, on_delete=models.PROTECT, related_name="achats")
    courriel = models.EmailField(blank=True, help_text="Fourni par Stripe une fois le paiement fait.")
    nom = models.CharField(max_length=150, blank=True)

    # Prix figé au moment de l'achat : un changement de prix dans l'admin ne modifie pas les ventes passées
    montant = models.DecimalField("montant avant taxes", max_digits=7, decimal_places=2)
    montant_total = models.DecimalField("montant payé (taxes incluses)", max_digits=8, decimal_places=2, null=True, blank=True)
    devise = models.CharField(max_length=3, default="cad")

    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE)
    stripe_session = models.CharField("session Stripe", max_length=255, unique=True)
    stripe_paiement = models.CharField("paiement Stripe", max_length=255, blank=True)

    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    telechargements = models.PositiveSmallIntegerField("nombre de téléchargements", default=0)
    expire_le = models.DateTimeField("lien valide jusqu'au", null=True, blank=True)

    cree_le = models.DateTimeField("créé le", auto_now_add=True)
    paye_le = models.DateTimeField("payé le", null=True, blank=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "achat"
        verbose_name_plural = "achats"

    def __str__(self):
        return f"{self.numero} · {self.ressource.titre}"

    @property
    def numero(self):
        annee = self.cree_le.year if self.cree_le else timezone.now().year
        return f"A-{annee}-{self.pk:03d}"

    def marquer_paye(self, courriel, nom, montant_total, paiement):
        self.statut = self.Statut.PAYE
        self.courriel = courriel or self.courriel
        self.nom = nom or self.nom
        self.montant_total = montant_total
        self.stripe_paiement = paiement or ""
        self.paye_le = timezone.now()
        self.expire_le = self.paye_le + self.DUREE_LIEN
        self.save()

    @property
    def lien_valide(self):
        return (
            self.statut == self.Statut.PAYE
            and self.expire_le is not None
            and timezone.now() <= self.expire_le
            and self.telechargements < self.TELECHARGEMENTS_MAX
        )

    def get_lien_telechargement(self):
        return reverse("achat_telecharger", args=[self.jeton])

    def afficher_montant(self):
        return format_montant(self.montant_total or self.montant)


# =============================================================================
# Demandes entrantes : contact, consultation, diagnostic et soumission
# =============================================================================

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
    courriel = models.EmailField("adresse courriel")
    type_organisation = models.CharField("type d'organisation", max_length=10, choices=TypeOrganisation.choices)
    description = models.TextField("message", max_length=3000)

    # Champs facultatifs : le formulaire public se limite à nom, courriel, type et message
    organisation = models.CharField("nom de l'organisation", max_length=150, blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    secteur = models.CharField("secteur d'activité", max_length=20, choices=Secteur.choices, blank=True)
    taille = models.CharField("taille de l'organisation", max_length=10, choices=Taille.choices, blank=True)
    moyen_communication = models.CharField(
        "moyen de communication préféré", max_length=10, choices=Moyen.choices, blank=True
    )
    objet = models.CharField("objet de la demande", max_length=200, blank=True)

    consentement_le = models.DateTimeField("consentement donné le")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.NOUVELLE)
    note_interne = models.TextField(blank=True)
    cree_le = models.DateTimeField("reçue le", auto_now_add=True)

    class Meta:
        ordering = ["-cree_le"]
        verbose_name = "demande de contact"
        verbose_name_plural = "demandes de contact"

    def __str__(self):
        return f"{self.numero} · {self.organisation or self.nom}"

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
        if self.heure_debut and self.heure_fin and self.heure_fin <= self.heure_debut:
            raise ValidationError("L'heure de fin doit être après l'heure de début.")


class DisponibiliteDate(models.Model):
    date = models.DateField()
    heure_debut = models.TimeField("de")
    heure_fin = models.TimeField("à")
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["date", "heure_debut"]
        verbose_name = "date disponible"
        verbose_name_plural = "dates disponibles"

    def __str__(self):
        return f"{self.date:%Y-%m-%d} {self.heure_debut:%H:%M}–{self.heure_fin:%H:%M}"

    def clean(self):
        if self.heure_debut and self.heure_fin and self.heure_fin <= self.heure_debut:
            raise ValidationError("L'heure de fin doit être après l'heure de début.")
        if self.date and self.date < timezone.localdate():
            raise ValidationError("Choisissez une date à venir.")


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
        "type d'organisation", max_length=10, choices=TypeOrganisation.choices, default=TypeOrganisation.PME
    )
    mode = models.CharField("mode de rencontre", max_length=10, choices=Mode.choices, default=Mode.VISIO)
    besoin = models.TextField("décrivez brièvement votre besoin", max_length=2000, blank=True)

    # Vide pour un rendez-vous saisi dans l'admin (ex. : pris par téléphone)
    consentement_le = models.DateTimeField(
        "consentement donné en ligne le", null=True, blank=True,
        help_text="Rempli automatiquement lors d'une réservation sur le site.",
    )
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.CONFIRME)
    lien_visio = models.URLField("lien de visioconférence", blank=True)
    note_interne = models.TextField(blank=True)
    jeton = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    # Copie de « debut » pour les rendez-vous confirmés seulement : l'unicité empêche
    # deux réservations sur la même plage, avec toutes les bases (MySQL compris)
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
    """Diagnostic interactif : non lié sur le site pour l'instant, conservé pour une version ultérieure."""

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
        "type d'organisation", max_length=20, choices=[(Clientele.PME, "PME"), (Clientele.OBNL, "OBNL")]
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


class DemandeSoumission(models.Model):
    class TypeOrganisation(models.TextChoices):
        PME = "PME", "PME"
        OBNL = "OBNL", "OBNL"

    class Intervention(models.TextChoices):
        PONCTUELLE = "ponctuelle", "Ponctuelle"
        PROJET = "projet", "Projet"
        MENSUEL = "mensuel", "Accompagnement mensuel"

    class Urgence(models.TextChoices):
        URGENT = "urgent", "Urgent (moins de 2 semaines)"
        NORMAL = "normal", "D'ici 1 à 3 mois"
        FLEXIBLE = "flexible", "Flexible"

    class Budget(models.TextChoices):
        MOINS_5000 = "moins_5000", "Moins de 5 000 $"
        DE_5000_A_10000 = "5000_10000", "5 000 $ à 10 000 $"
        DE_10000_A_25000 = "10000_25000", "10 000 $ à 25 000 $"
        PLUS_25000 = "plus_25000", "Plus de 25 000 $"
        INCONNU = "inconnu", "Je ne sais pas encore"

    class Provenance(models.TextChoices):
        GOOGLE = "google", "Recherche Google"
        RESEAUX = "reseaux", "Réseaux sociaux"
        RECOMMANDATION = "recommandation", "Recommandation"
        EVENEMENT = "evenement", "Événement"
        AUTRE = "autre", "Autre"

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
        "type d'organisation", max_length=10, choices=TypeOrganisation.choices, default=TypeOrganisation.PME
    )
    nb_personnes = models.PositiveIntegerField("nombre d'employés ou de bénévoles")
    secteur = models.CharField(
        "secteur d'activité", max_length=20, choices=DemandeContact.Secteur.choices, blank=True
    )

    service = models.ForeignKey(
        Service, null=True, on_delete=models.SET_NULL, related_name="soumissions", verbose_name="service recherché"
    )
    autres_services = models.ManyToManyField(
        Service, blank=True, related_name="soumissions_secondaires", verbose_name="autres services d'intérêt"
    )
    intervention = models.CharField(
        "type d'intervention souhaité", max_length=12, choices=Intervention.choices, default=Intervention.PROJET
    )
    urgence = models.CharField("niveau d'urgence", max_length=10, choices=Urgence.choices, default=Urgence.NORMAL)
    echeancier = models.CharField("échéancier souhaité", max_length=120, blank=True)
    description = models.TextField("description détaillée du mandat", max_length=5000)
    budget = models.CharField("budget estimatif", max_length=15, choices=Budget.choices, blank=True)
    provenance = models.CharField(
        "comment nous avez-vous connus ?", max_length=20, choices=Provenance.choices, blank=True
    )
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
    """Trace de chaque changement de statut : qui, quoi, quand."""

    soumission = models.ForeignKey(DemandeSoumission, on_delete=models.CASCADE, related_name="historique")
    statut = models.CharField(max_length=12, choices=DemandeSoumission.Statut.choices)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-le"]
        verbose_name = "changement de statut"
        verbose_name_plural = "historique"

    def __str__(self):
        auteur = (self.par.get_full_name() or self.par.username) if self.par else "Système"
        return f"{self.get_statut_display()} par {auteur}"


# =============================================================================
# Réglages du site et infolettre
# =============================================================================

class Parametres(models.Model):
    """Fiche unique (pk = 1) modifiable dans l'admin, disponible dans tous les templates."""

    nom_entreprise = models.CharField("nom de l'entreprise", max_length=150, default="Partenaire RH et opérations")
    courriel_public = models.EmailField("courriel affiché sur le site", blank=True)
    telephone = models.CharField("téléphone", max_length=30, blank=True)
    region = models.CharField("région desservie", max_length=120, default="Tout le Québec")
    courriel_notifications = models.EmailField(
        "courriel des notifications", blank=True,
        help_text="Reçoit les avis de demandes, soumissions, rendez-vous et achats.",
    )
    responsable_rp = models.CharField(
        "responsable de la protection des renseignements personnels", max_length=150, blank=True
    )
    delai_minimum_heures = models.PositiveSmallIntegerField("délai minimum avant un rendez-vous (heures)", default=12)
    horizon_jours = models.PositiveSmallIntegerField("réservation possible jusqu'à (jours)", default=60)
    linkedin = models.URLField(blank=True)
    facebook = models.URLField(blank=True)

    photo = models.ImageField("photo (page À propos)", upload_to="a-propos/", blank=True)
    nom_responsable = models.CharField("nom de la fondatrice", max_length=120, blank=True)
    titre_responsable = models.CharField("titre", max_length=150, blank=True, default="Fondatrice")
    parcours = models.TextField("parcours (page À propos)", blank=True, help_text="Ligne vide entre les paragraphes.")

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
    """Inscription en double confirmation : l'abonné devient actif après le clic dans le courriel."""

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