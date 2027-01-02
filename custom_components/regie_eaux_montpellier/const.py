"""Constants for the Montpellier water integration."""

DOMAIN = "regie_eaux_montpellier"
NAME = "Régie des eaux Montpellier"
BASE_URL = "https://ael.regiedeseaux3m.fr"
CONF_CONTRACT = "contract"
CONF_ALERT_PER_DAY = "alert_per_day"
CONF_ALERT_THRESHOLD = "alert_threshold"
CONF_COST_ENABLED = "cost_enabled"
CONF_TARIFFS = "tariffs"
DEFAULT_ALERT_THRESHOLD = 0
STALE_AFTER_HOURS = 72

# UTC epoch seconds, -1 means until manual reconnection.
CONF_REAUTH_DEFERRED_UNTIL = "reauth_deferred_until"
REAUTH_IGNORED = -1
