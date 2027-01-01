from django.urls import path

from . import views

urlpatterns = [
    # Pages de contenu
    path("", views.AccueilView.as_view(), name="accueil"),
    path("a-propos/", views.AProposView.as_view(), name="a_propos"),
    path("services/", views.ServicesView.as_view(), name="services"),
    path("services/<slug:slug>/", views.ServiceDetailView.as_view(), name="service_detail"),
    path("forfaits/", views.ForfaitsView.as_view(), name="forfaits"),
    path("vos-defis/", views.MissionsView.as_view(), name="missions"),
    path("ressources/", views.RessourcesView.as_view(), name="ressources"),
    path("ressources/<slug:slug>/", views.RessourceDetailView.as_view(), name="ressource_detail"),
    path("page/<slug:slug>/", views.PageView.as_view(), name="page"),

    # Ventes de ressources
    path("ressources/<slug:slug>/acheter/", views.AcheterRessourceView.as_view(), name="ressource_acheter"),
    path("achat/merci/", views.AchatMerciView.as_view(), name="achat_merci"),
    path("achat/telecharger/<uuid:jeton>/", views.TelechargerAchatView.as_view(), name="achat_telecharger"),
    path("stripe/webhook/", views.StripeWebhookView.as_view(), name="stripe_webhook"),

    # Contact
    path("contact/", views.ContactView.as_view(), name="contact"),
    path("contact/merci/", views.ContactMerciView.as_view(), name="contact_merci"),

    # Consultation gratuite
    path("consultation/", views.ConsultationView.as_view(), name="consultation"),
    path("consultation/merci/", views.ConsultationMerciView.as_view(), name="consultation_merci"),
    path("consultation/annuler/<uuid:jeton>/", views.AnnulerConsultationView.as_view(), name="consultation_annuler"),

    # Demande de soumission
    path("soumission/", views.SoumissionView.as_view(), name="soumission"),
    path("soumission/merci/", views.SoumissionMerciView.as_view(), name="soumission_merci"),

    # Infolettre
    path("infolettre/", views.InfolettreView.as_view(), name="infolettre"),
    path("infolettre/merci/", views.InfolettreMerciView.as_view(), name="infolettre_merci"),
    path("infolettre/confirmer/<uuid:jeton>/", views.InfolettreConfirmerView.as_view(), name="infolettre_confirmer"),
    path("infolettre/desabonner/<uuid:jeton>/", views.InfolettreDesabonnerView.as_view(), name="infolettre_desabonner"),

    # Diagnostic : aucun lien sur le site pour l'instant, conservé pour une version ultérieure
    path("diagnostic/", views.DiagnosticView.as_view(), name="diagnostic"),
    path("diagnostic/resultat/<uuid:jeton>/", views.DiagnosticResultatView.as_view(), name="diagnostic_resultat"),
]