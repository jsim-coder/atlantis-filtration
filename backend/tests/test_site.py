from __future__ import annotations

import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from atlantis import __version__
from atlantis.security_headers import CONTENT_SECURITY_POLICY, SECURITY_HEADERS
from atlantis.static_site import make_server, site_root

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "frontend" / "src" / "index.html"
TEMPLATE = REPO / "infrastructure" / "site.yaml"
POLICY = REPO / "infrastructure" / "github-deploy-policy.json"
WORKFLOW = REPO / ".github" / "workflows" / "deploy-site.yml"


def test_version_is_the_ideation_release() -> None:
    assert __version__ == "0.1.0"


def test_landing_page_matches_the_concept_copy() -> None:
    html = PAGE.read_text(encoding="utf-8")
    assert "Cleaner water from <em>every tap</em> in your home." in html
    assert "Sydney · Licensed plumbers" in html
    assert "We measure first, then recommend" in html
    assert "Australian Drinking Water Guidelines" in html
    assert "[Your phone number]" in html
    assert "[Your email address]" in html
    assert "Licence no. [Your licence number]" in html
    assert "frame-runtime" not in html
    assert "claude.ai" not in html
    assert "<script src=\"js/copy.js\"></script>" in html
    assert "innerHTML" not in html


def test_logo_files_are_pngs() -> None:
    for name in ("atlantis-mark.png", "atlantis-wordmark.png"):
        data = (site_root() / name).read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")


def test_copy_script_does_not_inject_html() -> None:
    script = (site_root() / "js" / "copy.js").read_text(encoding="utf-8")
    assert "textContent" in script
    for banned in ("innerHTML", "eval(", "document.write", "new Function"):
        assert banned not in script


def test_template_is_private_https_and_low_cost() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    certificate = (REPO / "infrastructure" / "certificate.yaml").read_text(encoding="utf-8")
    assert "Deploy this stack in ap-southeast-2" in template
    assert "AWS::S3::Bucket" in template
    assert "AWS::CertificateManager::Certificate" not in template
    assert "Deploy this stack in us-east-1" in certificate
    assert "AWS::CertificateManager::Certificate" in certificate
    assert "AWS::S3::Bucket" not in certificate
    assert CONTENT_SECURITY_POLICY in template
    for flag in (
        "BlockPublicAcls: true",
        "IgnorePublicAcls: true",
        "BlockPublicPolicy: true",
        "RestrictPublicBuckets: true",
    ):
        assert flag in template
    assert "OriginAccessControl" in template
    assert "TLSv1.2_2021" in template
    assert "redirect-to-https" in template
    assert "PriceClass_200" in template
    assert "Principal: \"*\"" not in template
    assert "PublicRead" not in template
    for paid_or_unused in ("AWS::Lambda", "AWS::DynamoDB", "AWS::WAFv2", "AWS::ApiGateway"):
        assert paid_or_unused not in template


def test_github_deploy_has_no_long_lived_keys() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    policy = POLICY.read_text(encoding="utf-8")
    assert "id-token: write" in workflow
    assert "workflow_dispatch:" in workflow
    assert "role-to-assume:" in workflow
    assert "AWS_ACCESS_KEY_ID" not in workflow
    assert "AWS_SECRET_ACCESS_KEY" not in workflow
    assert "__ACCOUNT_ID__" in policy
    assert "__HOSTED_ZONE_ID__" in policy
    assert "ap-southeast-2:__ACCOUNT_ID__:stack/atlantis-filtration-site" in policy
    assert "us-east-1:__ACCOUNT_ID__:stack/atlantis-filtration-certificate" in policy
    assert "arn:aws:iam::" not in policy
    for forbidden in ("s3:*", "iam:*", "lambda:", "dynamodb:"):
        assert forbidden not in policy


def test_local_server_sends_security_headers_and_hides_listings() -> None:
    server = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            body = response.read().decode("utf-8")
            assert response.status == 200
            assert "Atlantis Water Filtration" in body
            for name, value in SECURITY_HEADERS.items():
                assert response.headers[name] == value

        with urlopen(f"http://127.0.0.1:{port}/js/copy.js", timeout=5) as response:
            assert response.status == 200
            assert response.headers["X-Content-Type-Options"] == "nosniff"

        request = Request(f"http://127.0.0.1:{port}/js/", method="GET")
        try:
            urlopen(request, timeout=5)
            raise AssertionError("directory listing was allowed")
        except HTTPError as error:
            assert error.code == 404
            assert b"Page not found" in error.read()

        post = Request(f"http://127.0.0.1:{port}/", data=b"{}", method="POST")
        try:
            urlopen(post, timeout=5)
            raise AssertionError("POST was allowed")
        except HTTPError as error:
            assert error.code == 405
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
