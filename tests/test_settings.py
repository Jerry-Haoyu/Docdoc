"""Check the clinic address setting:  python3 -m tests.test_settings   (uses an in-memory database)"""
import os

os.environ["EMR_DB"] = ":memory:"
from emr.db import setting
from emr.pages.patient import patient_form as new_patient_form
from emr.pages.settings import save_clinic, settings_page

assert setting("clinic_address") == "" and 'data-near=""' in new_patient_form()  # not set: search anywhere
save_clinic({"address": '北京市朝阳区建国路 "</script>', "lat": "39.9066", "lon": "116.4806"})
assert setting("clinic_lat") == "39.9066"
assert 'data-near="39.9066,116.4806"' in new_patient_form()  # new patients' addresses are looked up near the clinic
html = settings_page({})
assert "showMap(" in html and "</script>\"" not in html and "&quot;&lt;/script&gt;" in html  # the address is escaped
save_clinic({"address": "某地"})  # not found on the map: no position, so no nearby limit
assert 'data-near=""' in new_patient_form()
for bad in ({"lat": "999", "lon": "0"}, {"lon": "0"}, {"lat": "1", "lon": '"><script>alert(1)</script>'}, {"lat": "nan", "lon": "0"}):
    try:
        save_clinic({"address": "x", **bad})  # out of range / one without the other / not a number
        raise AssertionError(bad)
    except ValueError:
        pass
assert setting("clinic_lon") == ""  # nothing was stored
print("ok")
