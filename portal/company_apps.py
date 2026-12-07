"""The official application list: names, links, categories and logos.

Used by the data migration and by ``manage.py update_company_apps`` so both do exactly the same thing.
An entry with ``icon=None`` keeps whatever logo the application already has.
"""

# (name, [other names it may already be stored under], url, category, description, icon file under static/assets/apps/ or None)
APPLICATIONS = [
    ("Vishakha Group", ["Vishakha", "Vishakha.com"], "https://www.vishakha.com/", "Company", "Vishakha Group website", "vishakha.png"),
    ("VRPL IOT", ["VRPL IoT"], "http://vrpliot.vishakhagroup.com:8080/", "Manufacturing", "VRPL IoT platform", "vrpl_iot.png"),
    ("Quest2Travel", [], "https://quest2travel.in/vishakha", "Travel", "Travel booking", "quest.png"),
    ("Legatrix", ["Legratrix", "Legatrix Vishakha"], "https://prod.legatrix.in/Legatrix-Vishakha-Live/", "Legal", "Legal compliance management", "legatrix.png"),
    ("Service Excellence Portal", [], "https://vresolved.vishakhapolyfab.com/", "Operations", "Service Excellence Portal", "vishakha.png"),
    ("Odoo", [], "https://odoo.vishakhapolyfab.com/web/database/selector", "Operations", "Odoo", None),
    ("PeopleStrong", [], "https://vishakha.peoplestrong.com/altLogin.jsf", "HR & People", "HR, attendance and leave", "peoplestrong.png"),
    ("CLMS", ["Labour Works", "LabourWorks"], "http://labourworks.vishakhagroup.com:251/labourworks/Login.aspx", "Compliance", "Contract labour management (Labour Works)", "clms.png"),
    ("Gyaanshala", ["GyaanShala", "Gyaanshala Learning Portal"], "https://gyaanshala.percipio.com/login?state=/#/", "Learning", "Vishakha learning portal", "gyaan.png"),
    ("SAP Fiori", ["SAP Fiori Prod."], "https://vpplwebwdp.vishakhapolyfab.com:44300/sap/bc/ui2/flp", "ERP & Finance", "SAP Fiori launchpad", None),
    ("ProcureGenie", ["Procuregenie"], "https://vishakhavendors.procuregenie.com/login", "Procurement", "Procurement", None),
    ("SAP Business One", [], "https://sapserver:8100/dispatcher/", "ERP & Finance", "SAP Business One", None),
    ("Shiksha", ["shiksha"], "https://shiksha.vishakha.live:5001/", "Learning", "Shiksha", "vishakha.png"),
    ("Delta 4", ["delta4", "delta 4", "deltafour", "delta four"], "https://vishakha.deltafour.co/", "Operations", "Delta 4", "delta4.svg"),
]


def apply(model, say=None):
    """Create or update every application above. Returns (created, updated)."""
    created = updated = 0
    for order, (name, aliases, url, category, description, icon) in enumerate(APPLICATIONS, 1):
        app = None
        for candidate in [name] + list(aliases):
            app = model.objects.filter(name__iexact=candidate).first()
            if app:
                break
        if app is None:
            app = model(name=name)
            created += 1
        else:
            updated += 1
        app.name = name
        app.url = url
        app.category = category
        if not app.description or app.description == app.name or app.description.lower() in {a.lower() for a in aliases}:
            app.description = description
        app.display_order = order
        app.is_active = True
        if icon:
            app.icon_path = f"assets/apps/{icon}"
            app.logo = None                      # an older uploaded logo would otherwise hide the new official one
        app.save()
        if say:
            say(f"{order:02d}. {app.name}: {app.url}")
    return created, updated
