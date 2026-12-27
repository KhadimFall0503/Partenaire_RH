from django.urls import path

from . import views

urlpatterns = [
    path("", views.AccueilView.as_view(), name="accueil"),
    path("services/", views.ServicesView.as_view(), name="services"),
    path("services/<slug:slug>/", views.ServiceDetailView.as_view(), name="service_detail"),
    path("forfaits/", views.ForfaitsView.as_view(), name="forfaits"),
    path("missions/", views.MissionsView.as_view(), name="missions"),
    path("ressources/", views.RessourcesView.as_view(), name="ressources"),
    path("ressources/<slug:slug>/", views.RessourceDetailView.as_view(), name="ressource_detail"),
    path("contact/", views.ContactView.as_view(), name="contact"),
    path("contact/merci/", views.ContactMerciView.as_view(), name="contact_merci"),
    path("consultation/", views.ConsultationView.as_view(), name="consultation"),
    path("consultation/merci/", views.ConsultationMerciView.as_view(), name="consultation_merci"),
    path("consultation/annuler/<uuid:jeton>/", views.AnnulerConsultationView.as_view(), name="consultation_annuler"),
    path("diagnostic/", views.DiagnosticView.as_view(), name="diagnostic"),
    path("diagnostic/resultat/<uuid:jeton>/", views.DiagnosticResultatView.as_view(), name="diagnostic_resultat"),
    path("soumission/", views.SoumissionView.as_view(), name="soumission"),
    path("soumission/merci/", views.SoumissionMerciView.as_view(), name="soumission_merci"),
    path("page/<slug:slug>/", views.PageView.as_view(), name="page"),
    path("infolettre/", views.InfolettreView.as_view(), name="infolettre"),
    path("infolettre/merci/", views.InfolettreMerciView.as_view(), name="infolettre_merci"),
    path("infolettre/confirmer/<uuid:jeton>/", views.InfolettreConfirmerView.as_view(), name="infolettre_confirmer"),
    path("infolettre/desabonner/<uuid:jeton>/", views.InfolettreDesabonnerView.as_view(), name="infolettre_desabonner"),
]