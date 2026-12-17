"""
test_ui_selenium.py - Headless Selenium E2E smoke test for the Streamlit + FastAPI stack.

Runs in CI (job: e2e-ui) when RUN_E2E_UI_TESTS=1 against a live Streamlit server
connected to FastAPI + PostgreSQL. Skips cleanly in offline local unit-test runs.
"""

from __future__ import annotations

import os
import pytest


@pytest.mark.skipif(
    os.getenv("RUN_E2E_UI_TESTS") != "1",
    reason="Selenium E2E UI tests require RUN_E2E_UI_TESTS=1 with live FastAPI + Streamlit.",
)
def test_streamlit_home_and_dashboard_render_without_exceptions():
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    ui_url = os.getenv("STREAMLIT_TEST_URL", "http://localhost:8501")

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1440,900")

    driver = webdriver.Chrome(options=options)
    try:
        driver.get(ui_url)
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "[data-testid='stAppViewContainer']"))
        )
        WebDriverWait(driver, 20).until(
            lambda d: "Business Intelligence Copilot" in d.page_source
        )
        body_text = driver.find_element(By.TAG_NAME, "body").text
        assert "Business Intelligence Copilot" in body_text
        assert "Traceback" not in body_text
        assert "StreamlitAPIException" not in body_text
    finally:
        driver.quit()
