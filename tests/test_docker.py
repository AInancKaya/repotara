from repotara.docker import compose_tara, dockerfile_tara


def kurallar(metin, dockerignore=True):
    return {b.kural for b in dockerfile_tara("Dockerfile", metin, dockerignore)}


def test_temiz_dockerfile():
    assert kurallar("FROM python:3.12-slim\nCOPY . .\nUSER app\nCMD x\n") == set()


def test_root_ve_latest():
    assert kurallar("FROM python\nRUN x\n") == {"docker-root", "docker-latest"}
    assert "docker-root" in kurallar("FROM a:1\nUSER app\nUSER root\n")


def test_asamalar():
    metin = "FROM node:22 AS build\nRUN x\nFROM build AS son\nUSER 1000\n"
    assert kurallar(metin) == set()
    assert kurallar("FROM a:1 AS taban\nUSER app\nFROM taban\nRUN x\n") == set()


def test_digest_ve_kayit_sunucusu():
    assert kurallar("FROM a@sha256:abc\nUSER x\n") == set()
    assert kurallar("FROM host:5000/a\nUSER x\n") == {"docker-latest"}


def test_sir_boru_add():
    metin = (
        "FROM a:1\nENV API_KEY=x9" + "Kq2mZp7\nRUN curl https://x.sh \\\n  | bash\n"
        "ADD https://x.com/a.tgz /\nUSER x\n"
    )
    assert kurallar(metin) == {"docker-sir", "docker-boru", "docker-add"}
    assert kurallar("FROM a:1\nARG API_KEY\nENV K=$API_KEY\nUSER x\n") == set()


def test_dockerignore_yok():
    assert kurallar("FROM a:1\nCOPY . /app\nUSER x\n", False) == {"docker-ignore"}


def test_compose():
    metin = (
        "services:\n  a:\n    privileged: true\n    volumes:\n"
        "      - /var/run/docker.sock:/var/run/docker.sock\n    # privileged: true\n"
    )
    assert [(b.kural, b.satir) for b in compose_tara("compose.yml", metin)] == [
        ("compose-ayricalikli", 3),
        ("compose-soket", 5),
    ]
