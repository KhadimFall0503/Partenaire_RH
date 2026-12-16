def menu(request):
    return {
        "menu_items": [
            ("accueil", "Accueil"),
            ("services", "Services"),
            ("forfaits", "Forfaits"),
            ("missions", "Missions PME et OBNL"),
            ("ressources", "Ressources"),
            ("contact", "Contact"),
        ]
    }