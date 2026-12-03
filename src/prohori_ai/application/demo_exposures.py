from prohori_ai.domain.poc_discovery import Exposure


def demo_php_exposure() -> Exposure:
    return Exposure(
        asset_id="demo-php-app",
        cve_id="CVE-2026-109618",
        component="PHP mod_php",
        version="8.4.26",
        evidence_id="demo-php-8.4.26-fixture",
    )
