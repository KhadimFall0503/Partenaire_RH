from django.urls import path
from .views import AccueilView, ServicesView, ServiceDetailView, ForfaitsView, MissionsView,RessourceDetailView,RessourcesView,ContactView,ContactMerciView,ConsultationMerciView,ConsultationView,AnnulerConsultationView

urlpatterns = [
    path("", AccueilView.as_view(), name="accueil"),
    path("services/", ServicesView.as_view(), name="services"),
    path("services/<slug:slug>/", ServiceDetailView.as_view(), name="service_detail"),
    path("forfaits/", ForfaitsView.as_view(), name="forfaits"),
    path("missions/", MissionsView.as_view(), name="missions"),
    path("ressources/", RessourcesView.as_view(), name="ressources"),
    path("ressources/<slug:slug>/", RessourceDetailView.as_view(), name="ressource_detail"),
    path("contact/", ContactView.as_view(), name="contact"),
    path("contact/merci/", ContactMerciView.as_view(), name="contact_merci"),
    path("consultation/", ConsultationView.as_view(), name="consultation"),
path("consultation/merci/", ConsultationMerciView.as_view(), name="consultation_merci"),
path("consultation/annuler/<uuid:jeton>/", AnnulerConsultationView.as_view(), name="consultation_annuler"),
]