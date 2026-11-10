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
    assert __version__ == "0.2.0"


def test_landing_page_matches_the_concept_copy() -> None:
    html = PAGE.read_text(encoding="utf-8")
    assert "Cleaner water from <em>every tap</em> in your home." in html
    assert "Sydney · Licensed plumbers" in html
    assert "We measure first, then recommend" in html
    assert "Australian Drinking Water Guidelines" in html
    assert "Licence no. 346051C" in html
    assert "Sydney and Surrounds" in html
    assert "[Your phone number]" not in html
    assert "[Your email address]" not in html
    assert "service@waterrelief247.com.au" not in html
    assert "James.Renouf@gmail.com" not in html
    assert "frame-runtime" not in html
    assert "claude.ai" not in html
    assert "<script src=\"js/booking.js\"></script>" in html
    assert "id=\"booking-form\"" in html
    assert "action=\"/api/bookings\"" in html
    assert "href=\"admin.html\"" in html
    assert "water_source" not in html
    assert "preferred_time" not in html
    assert "innerHTML" not in html


def test_logo_files_are_pngs() -> None:
    for name in ("atlantis-mark.png", "atlantis-wordmark.png"):
        data = (site_root() / name).read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")


def test_page_scripts_do_not_inject_html() -> None:
    for name in ("booking.js", "admin.js"):
        script = (site_root() / "js" / name).read_text(encoding="utf-8")
        assert "textContent" in script
        for banned in ("innerHTML", "eval(", "document.write", "new Function"):
            assert banned not in script


def test_admin_page_lists_bookings_without_publishing_the_inbox() -> None:
    html = (site_root() / "admin.html").read_text(encoding="utf-8")
    assert "noindex" in html
    assert "<th>Date</th><th>Phone</th><th>Email</th><th>Suburb</th><th>Status</th>" in html
    script = (site_root() / "js" / "admin.js").read_text(encoding="utf-8")
    assert "Add note" in script
    assert "Mark complete" in script
    assert "/api/bookings/update" in script
    assert "js/admin.js" in html
    assert "Forgot password" in html
    assert "forgotPassword" in script
    assert "localStorage" in script
    assert "James.Renouf@gmail.com" not in html
    assert "service@waterrelief247.com.au" not in html
    assert "innerHTML" not in html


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
    assert "AWS::WAFv2" not in template
    assert "AWS::ApiGateway::" not in template
    assert "AWS::DynamoDB::Table" in template
    assert "AWS::Lambda::Function" in template
    assert "AWS::ApiGatewayV2::Api" in template
    assert "PAY_PER_REQUEST" in template
    assert "dynamodb:PutItem" in template
    assert "dynamodb:Scan" not in template
    assert "dynamodb:GetItem" in template
    assert "dynamodb:UpdateItem" in template
    assert "ThrottlingRateLimit: 2" in template
    assert "ThrottlingBurstLimit: 5" in template
    assert "POST /api/bookings" in template
    assert "GET /api/bookings" in template
    assert "POST /api/bookings/update" in template
    assert "AuthorizationType: JWT" in template
    assert "AllowAdminCreateUserOnly: true" in template
    assert "GenerateSecret: false" in template
    assert "MfaConfiguration: \"ON\"" in template
    read_attributes = template.split("ReadAttributes:", 1)[1].split("WriteAttributes:", 1)[0]
    assert "email_verified" in read_attributes
    assert "AuthSessionValidity: 15" in template
    login_style = (REPO / "infrastructure" / "admin-login.css").read_text(encoding="utf-8")
    assert "#0b2644" in login_style
    assert "set-ui-customization" in (REPO / "scripts" / "deploy-aws.ps1").read_text(encoding="utf-8")
    assert "GroupName: admin" in template
    assert "dynamodb:Query" in template
    assert "atlantis-filtration-bookings" in template
    assert "DenyCloudFrontLambdaPackages" in template
    assert "James.Renouf@gmail.com,service@waterrelief247.com.au" in template
    assert "james.renouf@gmail.com" in template
    assert "CaseSensitive: false" in template
    assert "DeletionPolicy: Retain" in template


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
    assert "arn:aws:iam::__ACCOUNT_ID__:role/atlantis-filtration-booking" in policy
    assert "810393088923" not in policy
    assert "lambda:CreateFunction" in policy
    assert "cognito-idp:CreateUserPool" in policy
    assert "cognito-idp:*" not in policy
    assert "dynamodb:CreateTable" in policy
    assert "iam:PassRole" in policy
    assert "lambda.amazonaws.com" in policy
    for forbidden in ("s3:*", "iam:*", "lambda:*", "dynamodb:*", "ses:*", "dynamodb:PutItem", "ses:SendEmail"):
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

        with urlopen(f"http://127.0.0.1:{port}/js/booking.js", timeout=5) as response:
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
