from django import forms

from .models import DemandeContact,Diagnostic,RendezVous,DemandeSoumission,Service
from datetime import datetime

from django.core.exceptions import ValidationError
from .reservations import FUSEAU, Agenda

CLASSE_CHAMP = (
    "h-12 w-full rounded-xl border border-[#D6CFC3] bg-white px-4 text-[15px] text-encre "
    "placeholder:text-gray-400 transition focus:border-bordeaux focus:outline-none "
    "focus:ring-2 focus:ring-bordeaux/15"
)


class DemandeContactForm(forms.ModelForm):
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour traiter la demande."},
    )
    # Anti-spam : champ invisible, les robots le remplissent, les humains non.
    site_web = forms.CharField(required=False)

    class Meta:
        model = DemandeContact
        fields = [
            "nom", "organisation", "courriel", "telephone",
            "type_organisation", "secteur", "taille", "moyen_communication",
            "objet", "description",
        ]
        labels = {"telephone": "Téléphone (facultatif)"}
        widgets = {
            "nom": forms.TextInput(attrs={"placeholder": "Marie Tremblay", "autocomplete": "name"}),
            "organisation": forms.TextInput(attrs={"placeholder": "Votre organisation", "autocomplete": "organization"}),
            "courriel": forms.EmailInput(attrs={"placeholder": "vous@organisation.ca", "autocomplete": "email"}),
            "telephone": forms.TextInput(attrs={"placeholder": "514 555-0000", "autocomplete": "tel"}),
            "objet": forms.TextInput(attrs={"placeholder": "Ex. : structurer nos pratiques RH"}),
            "description": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Décrivez votre situation en quelques lignes. "
                               "N'incluez pas de renseignements personnels sur vos employés.",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        textes_vides = {
            "type_organisation": "PME / OBNL / Autre",
            "secteur": "Choisir un secteur",
            "taille": "Ex. : 10 à 49 employés",
            "moyen_communication": "Courriel / Téléphone / Visio",
        }
        for nom, texte in textes_vides.items():
            choix = [c for c in self.fields[nom].choices if c[0] != ""]
            self.fields[nom].choices = [("", texte)] + choix

        for nom, champ in self.fields.items():
            if nom in ("consentement", "site_web"):
                continue
            classes = CLASSE_CHAMP
            if isinstance(champ.widget, forms.Select):
                classes += " appearance-none pr-10 cursor-pointer"
            if isinstance(champ.widget, forms.Textarea):
                classes = classes.replace("h-12", "h-32") + " py-3.5 resize-y"
            champ.widget.attrs["class"] = classes

    def est_spam(self):
        return bool(self.cleaned_data.get("site_web"))
    
    
class RendezVousForm(forms.ModelForm):
    creneau = forms.CharField(
        error_messages={"required": "Choisissez un moment dans le calendrier."}
    )
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour réserver."},
    )
    site_web = forms.CharField(required=False)  # anti-spam

    class Meta:
        model = RendezVous
        fields = ["nom", "organisation", "courriel", "telephone",
                  "type_organisation", "mode", "besoin"]
        labels = {"nom": "Prénom et nom", "courriel": "Courriel", "organisation": "Organisation"}
        widgets = {
            "nom": forms.TextInput(attrs={"placeholder": "Marie Tremblay", "autocomplete": "name"}),
            "organisation": forms.TextInput(attrs={"placeholder": "Nom de votre organisation"}),
            "courriel": forms.EmailInput(attrs={"placeholder": "vous@organisation.ca", "autocomplete": "email"}),
            "telephone": forms.TextInput(attrs={"placeholder": "514 555-0000", "autocomplete": "tel"}),
            "type_organisation": forms.RadioSelect(attrs={"class": "sr-only"}),
            "mode": forms.RadioSelect(attrs={"class": "sr-only"}),
            "besoin": forms.Textarea(attrs={
                "rows": 5, "placeholder": "Ex. : nous embauchons notre premier employé…"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nom in ("nom", "organisation", "courriel", "telephone", "besoin"):
            classes = CLASSE_CHAMP
            if nom == "besoin":
                classes = classes.replace("h-12", "h-32") + " py-3.5 resize-y"
            self.fields[nom].widget.attrs["class"] = classes

    def clean_creneau(self):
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

    def est_spam(self):
        return bool(self.cleaned_data.get("site_web"))
    
    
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
            
            
TAILLE_MAX_FICHIER = 10 * 1024 * 1024


class DemandeSoumissionForm(forms.ModelForm):
    consentement = forms.BooleanField(
        required=True,
        error_messages={"required": "Votre consentement est nécessaire pour préparer une proposition."},
    )
    site_web = forms.CharField(required=False)

    class Meta:
        model = DemandeSoumission
        fields = [
            "nom", "organisation", "courriel", "telephone", "type_organisation", "nb_personnes",
            "service", "echeancier", "intervention", "description", "budget", "fichier",
        ]
        labels = {
            "courriel": "Courriel",
            "budget": "Budget estimatif (facultatif)",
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
            "description": forms.Textarea(attrs={"rows": 5, "placeholder": "Contexte, objectifs, livrables attendus…"}),
            "fichier": forms.FileInput(attrs={"class": "sr-only", "accept": ".pdf,.doc,.docx,.xls,.xlsx"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["service"].queryset = Service.objects.filter(actif=True).order_by("nom")
        self.fields["service"].required = True
        self.fields["service"].empty_label = "Choisir un service"
        self.fields["budget"].choices = [("", "Choisir une fourchette")] + [
            c for c in self.fields["budget"].choices if c[0] != ""
        ]

        champs_texte = [
            "nom", "organisation", "courriel", "telephone", "type_organisation",
            "nb_personnes", "service", "echeancier", "description", "budget",
        ]
        for nom in champs_texte:
            classes = CLASSE_CHAMP
            if nom in ("type_organisation", "service", "budget"):
                classes += " appearance-none pr-10 cursor-pointer"
            if nom == "description":
                classes = classes.replace("h-12", "h-32") + " py-3.5 resize-y"
            self.fields[nom].widget.attrs["class"] = classes

    def clean_fichier(self):
        fichier = self.cleaned_data.get("fichier")
        if fichier and fichier.size > TAILLE_MAX_FICHIER:
            raise forms.ValidationError("Le fichier dépasse 10 Mo.")
        return fichier

    def est_spam(self):
        return bool(self.cleaned_data.get("site_web"))
    
    
class InfolettreForm(forms.Form):
    courriel = forms.EmailField(
        label="Votre courriel",
        error_messages={"required": "Indiquez votre courriel.", "invalid": "Ce courriel n'est pas valide."},
        widget=forms.EmailInput(attrs={"placeholder": "Votre courriel", "autocomplete": "email"}),
    )
    site_web = forms.CharField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["courriel"].widget.attrs["class"] = CLASSE_CHAMP

    def est_spam(self):
        return bool(self.cleaned_data.get("site_web"))