from datetime import datetime

from django import forms
from django.core.exceptions import ValidationError

from .models import DemandeContact, DemandeSoumission, Diagnostic, RendezVous, Service
from .reservations import FUSEAU, Agenda

CLASSE_CHAMP = (
    "h-12 w-full rounded-xl border border-[#D6CFC3] bg-white px-4 text-[15px] text-encre "
    "placeholder:text-gray-400 transition focus:border-bordeaux focus:outline-none "
    "focus:ring-2 focus:ring-bordeaux/15"
)
CLASSE_LISTE = " appearance-none pr-10 cursor-pointer"

TAILLE_MAX_FICHIER = 10 * 1024 * 1024


def styliser(formulaire, champs, listes=(), zones_texte=()):
    """Applique le style Tailwind du site aux champs indiqués."""
    for nom in champs:
        classes = CLASSE_CHAMP
        if nom in listes:
            classes += CLASSE_LISTE
        if nom in zones_texte:
            classes = classes.replace("h-12", "h-32") + " py-3.5 resize-y"
        formulaire.fields[nom].widget.attrs["class"] = classes


def remplacer_choix_vide(formulaire, textes):
    """Remplace l'option « --------- » des listes par un texte d'invite."""
    for nom, texte in textes.items():
        choix = [c for c in formulaire.fields[nom].choices if c[0] != ""]
        formulaire.fields[nom].choices = [("", texte)] + choix


class AntiSpamMixin:
    """Champ caché « site_web » : les humains ne le voient pas, les robots le remplissent."""

    def est_spam(self):
        return bool(self.cleaned_data.get("site_web"))


# =============================================================================
# Contact : formulaire court (nom, courriel, type d'organisation, message)
# =============================================================================

class DemandeContactForm(AntiSpamMixin, forms.ModelForm):
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour traiter la demande."},
    )
    site_web = forms.CharField(required=False)

    class Meta:
        model = DemandeContact
        fields = ["nom", "courriel", "type_organisation", "description"]
        labels = {"nom": "Nom et prénom", "courriel": "Courriel", "description": "Votre message"}
        widgets = {
            "nom": forms.TextInput(attrs={"placeholder": "Marie Tremblay", "autocomplete": "name"}),
            "courriel": forms.EmailInput(attrs={"placeholder": "vous@organisation.ca", "autocomplete": "email"}),
            "type_organisation": forms.RadioSelect(attrs={"class": "sr-only"}),
            "description": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Décrivez brièvement votre besoin. "
                               "N'incluez pas de renseignements personnels sur vos employés.",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Le formulaire public ne propose que PME et OBNL
        self.fields["type_organisation"].choices = [
            (DemandeContact.TypeOrganisation.PME, "PME"),
            (DemandeContact.TypeOrganisation.OBNL, "OBNL"),
        ]
        self.fields["type_organisation"].error_messages["required"] = "Choisissez votre type d'organisation."
        styliser(self, ["nom", "courriel", "description"], zones_texte=["description"])


# =============================================================================
# Consultation gratuite
# =============================================================================

class RendezVousForm(AntiSpamMixin, forms.ModelForm):
    creneau = forms.CharField(error_messages={"required": "Choisissez un moment dans le calendrier."})
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour réserver."},
    )
    site_web = forms.CharField(required=False)

    class Meta:
        model = RendezVous
        fields = ["nom", "organisation", "courriel", "telephone", "type_organisation", "mode", "besoin"]
        labels = {"nom": "Prénom et nom", "courriel": "Courriel", "organisation": "Organisation"}
        widgets = {
            "nom": forms.TextInput(attrs={"placeholder": "Marie Tremblay", "autocomplete": "name"}),
            "organisation": forms.TextInput(attrs={"placeholder": "Nom de votre organisation"}),
            "courriel": forms.EmailInput(attrs={"placeholder": "vous@organisation.ca", "autocomplete": "email"}),
            "telephone": forms.TextInput(attrs={"placeholder": "514 555-0000", "autocomplete": "tel"}),
            "type_organisation": forms.RadioSelect(attrs={"class": "sr-only"}),
            "mode": forms.RadioSelect(attrs={"class": "sr-only"}),
            "besoin": forms.Textarea(attrs={"rows": 5, "placeholder": "Ex. : nous préparons une embauche…"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        styliser(self, ["nom", "organisation", "courriel", "telephone", "besoin"], zones_texte=["besoin"])

    def clean_creneau(self):
        # La plage est revérifiée côté serveur : elle a pu être prise entre-temps
        valeur = self.cleaned_data["creneau"]
        try:
            debut = datetime.fromisoformat(valeur)
        except ValueError:
            raise ValidationError("Choisissez un moment dans le calendrier.")
        if debut.tzinfo is None:
            raise ValidationError("Choisissez un moment dans le calendrier.")
        debut = debut.astimezone(FUSEAU)
        jour = debut.date()
        if debut not in Agenda(jour, jour).creneaux(jour):
            raise ValidationError("Ce moment n'est plus disponible. Choisissez-en un autre.")
        return debut

    def clean(self):
        donnees = super().clean()
        if donnees.get("mode") == RendezVous.Mode.TELEPHONE and not donnees.get("telephone"):
            self.add_error("telephone", "Indiquez un numéro pour une rencontre par téléphone.")
        return donnees


# =============================================================================
# Diagnostic (non lié sur le site pour l'instant, conservé pour une version ultérieure)
# =============================================================================

class DiagnosticForm(forms.ModelForm):
    class Meta:
        model = Diagnostic
        fields = ["type_organisation", "besoin", "taille", "intervention", "echeance"]
        widgets = {
            "type_organisation": forms.RadioSelect(attrs={"class": "sr-only"}),
            "besoin": forms.RadioSelect(attrs={"class": "sr-only"}),
            "taille": forms.RadioSelect(attrs={"class": "sr-only"}),
            "intervention": forms.RadioSelect(attrs={"class": "sr-only"}),
            "echeance": forms.RadioSelect(attrs={"class": "sr-only"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            champ.choices = [choix for choix in champ.choices if choix[0] != ""]
            champ.error_messages["required"] = "Choisissez une réponse pour continuer."


# =============================================================================
# Demande de soumission
# =============================================================================

class DemandeSoumissionForm(AntiSpamMixin, forms.ModelForm):
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour préparer une proposition."},
    )
    site_web = forms.CharField(required=False)

    class Meta:
        model = DemandeSoumission
        fields = [
            "nom", "organisation", "courriel", "telephone", "type_organisation", "nb_personnes",
            "secteur", "service", "autres_services", "echeancier", "urgence", "intervention",
            "description", "budget", "provenance", "fichier",
        ]
        labels = {
            "courriel": "Courriel",
            "secteur": "Secteur d'activité (facultatif)",
            "budget": "Budget estimatif (facultatif)",
            "provenance": "Comment nous avez-vous connus ? (facultatif)",
            "fichier": "Document pertinent (facultatif)",
        }
        widgets = {
            "nom": forms.TextInput(attrs={"placeholder": "Marie Tremblay", "autocomplete": "name"}),
            "organisation": forms.TextInput(attrs={"placeholder": "Votre organisation", "autocomplete": "organization"}),
            "courriel": forms.EmailInput(attrs={"placeholder": "vous@organisation.ca", "autocomplete": "email"}),
            "telephone": forms.TextInput(attrs={"placeholder": "514 555-0000", "autocomplete": "tel"}),
            "nb_personnes": forms.NumberInput(attrs={"placeholder": "Ex. : 25", "min": 1}),
            "echeancier": forms.TextInput(attrs={"placeholder": "Ex. : d'ici mars 2027"}),
            "intervention": forms.RadioSelect(attrs={"class": "sr-only"}),
            "autres_services": forms.CheckboxSelectMultiple(
                attrs={"class": "mt-0.5 h-4 w-4 shrink-0 accent-bordeaux"}
            ),
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": "Contexte, objectifs, livrables attendus…"}),
            "fichier": forms.FileInput(attrs={"class": "sr-only", "accept": ".pdf,.doc,.docx,.xls,.xlsx"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        services_actifs = Service.objects.filter(actif=True).order_by("nom")
        self.fields["service"].queryset = services_actifs
        self.fields["service"].required = True
        self.fields["service"].empty_label = "Choisir un service"
        self.fields["autres_services"].queryset = services_actifs
        self.fields["autres_services"].label = "Autres services qui vous intéressent (facultatif)"

        remplacer_choix_vide(self, {
            "secteur": "Choisir un secteur",
            "budget": "Choisir une fourchette",
            "provenance": "Choisir une réponse",
        })

        styliser(
            self,
            [
                "nom", "organisation", "courriel", "telephone", "type_organisation", "nb_personnes",
                "secteur", "service", "echeancier", "urgence", "description", "budget", "provenance",
            ],
            listes=["type_organisation", "secteur", "service", "urgence", "budget", "provenance"],
            zones_texte=["description"],
        )

    def clean_fichier(self):
        fichier = self.cleaned_data.get("fichier")
        if fichier and fichier.size > TAILLE_MAX_FICHIER:
            raise ValidationError("Le fichier dépasse 10 Mo.")
        return fichier

    def clean(self):
        donnees = super().clean()
        # Le service principal ne doit pas être répété dans les autres services
        principal = donnees.get("service")
        autres = donnees.get("autres_services")
        if principal and autres is not None:
            donnees["autres_services"] = autres.exclude(pk=principal.pk)
        return donnees


# =============================================================================
# Infolettre
# =============================================================================

class InfolettreForm(AntiSpamMixin, forms.Form):
    courriel = forms.EmailField(
        label="Votre courriel",
        error_messages={"required": "Indiquez votre courriel.", "invalid": "Ce courriel n'est pas valide."},
        widget=forms.EmailInput(attrs={"placeholder": "Votre courriel", "autocomplete": "email"}),
    )
    site_web = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        styliser(self, ["courriel"])