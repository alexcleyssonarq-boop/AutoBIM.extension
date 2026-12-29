# -*- coding: utf-8 -*-
"""Dimensionamento em centímetros. As cotas da prévia são independentes do Revit."""
import math

try:
    unicode
except NameError:
    unicode = str


def numero(valor, minimo=0.1, maximo=10000, inteiro=False):
    try:
        n = float(unicode(valor).strip().replace(",", "."))
    except (ValueError, TypeError):
        raise ValueError(u"Informe um número válido.")
    if not minimo <= n <= maximo or (inteiro and int(n) != n):
        raise ValueError(u"Informe {} entre {:g} e {:g}.".format(
            u"um inteiro" if inteiro else u"um valor", minimo, maximo))
    return int(n) if inteiro else n


def _perfil(uso, pontos, raio=None):
    return dict(uso=uso, pontos=pontos, raio=raio)


def _piso_automatico(espelho):
    return min(32, max(28, 64 - 2 * espelho))


def sugerir_espelhos(h, piso, limite=None, minimo=0.):
    h = float(h)

    # Prioriza soluções admissíveis, depois o espelho mais próximo de 17 cm.
    def custo(n):
        e = h / n
        p = piso if piso is not None else max(minimo, _piso_automatico(e))
        return (not 16 <= e <= 18, not 63 <= p + 2 * e <= 65, abs(e - 17))
    inicio = max(2, int(h / 18))
    if limite is not None:
        inicio = max(inicio, int(math.ceil(h / limite - 1.e-8)))
    if inicio > 1000:
        raise ValueError(u"O limite do tipo exigiria mais de 1000 espelhos.")
    fim = max(inicio, int(math.ceil(h / 16)))
    return min(range(inicio, min(1000, fim) + 1), key=custo)


def escada(desnivel=300, n=None, piso=None, largura=120, esp_piso=3, esp_espelho=2,
           nariz=1.5, patamar=15):
    h = numero(desnivel)
    if piso is not None:
        piso = numero(piso)
    n = sugerir_espelhos(h, piso) if n is None else numero(n, 2, 1000, True)
    e = h / n
    p = _piso_automatico(e) if piso is None else piso
    largura = numero(largura)
    t = numero(esp_piso)
    r = numero(esp_espelho)
    b = numero(nariz, 0)
    if e - t < 0.1 or r >= p or b >= p or (b and min(b, t) < 0.3):
        raise ValueError(u"Confira espessuras e nariz em relação ao piso e ao espelho.")
    avisos = []
    passo = 2 * e + p
    if not 16 <= e <= 18:
        avisos.append(u"Espelho fora de 16–18 cm.")
    if not 28 <= p <= 32:
        avisos.append(u"Piso fora de 28–32 cm.")
    if not 63 <= passo <= 65:
        avisos.append(u"Blondel fora de 63–65 cm.")
    if largura < 120:
        avisos.append(u"Rota acessível requer largura mínima de 120 cm.")
    if b > 1.5:
        avisos.append(u"Nariz acima de 1,5 cm.")
    if h > 320:
        avisos.append(u"Prever patamares a cada 3,20 m de desnível, no máximo.")
    perfis = {
        "piso": _perfil("StairTread", [(0, 0), (p, 0), (p, -t), (0, -t)]),
        "espelho": _perfil("StairRiser", [(0, 0), (r, 0), (r, t - e), (0, t - e)]),
    }
    if b:
        c = min(t, b) / 3.0
        perfis["nariz"] = _perfil("StairNosing", [(0, 0), (-b + c, 0), (-b, -c), (-b, -t), (0, -t)])
    return dict(modo="escada", desnivel=h, n=n, piso=p, espelho=e, largura=largura, passo=passo,
                esp_piso=t, esp_espelho=r, nariz=b, patamar=numero(patamar),
                perfis=perfis, avisos=avisos)


def guarda(topo=110, alto=92, baixo=70, diametro=4, altura_secao=4, retangular=False,
           inicio=30, fim=30, folga=4, travessas=0):
    topo, alto, baixo = [numero(x) for x in (topo, alto, baixo)]
    inicio, fim, folga = [numero(x, 0) for x in (inicio, fim, folga)]
    qt = numero(travessas, 0, 100, True)
    d = numero(diametro)
    h = numero(altura_secao) if retangular else d
    if alto - baixo <= h or baixo <= h or topo <= alto or topo / (qt + 1) <= h:
        raise ValueError(u"Confira a ordem das alturas e o espaço livre entre barras.")
    avisos = []
    if (alto, baixo) != (92, 70):
        avisos.append(u"Alturas de referência de 92 e 70 cm.")
    if min(inicio, fim) < 30:
        avisos.append(u"Prolongar ao menos 30 cm em cada ponta.")
    if folga < 4:
        avisos.append(u"Folga livre mínima de 4 cm.")
    if qt:
        avisos.append(u"Verifique escalabilidade e vãos do guarda-corpo no projeto.")
    if retangular:
        avisos.append(u"Seção retangular fora do padrão de empunhadura da NBR 9050.")
        pontos = [(-d / 2, 0), (d / 2, 0), (d / 2, -h), (-d / 2, -h)]
        raio = None
    else:
        if not 3 <= d <= 4.5:
            avisos.append(u"Diâmetro de referência de 3 a 4,5 cm.")
        raio = d / 2
        pontos = [(raio * math.cos(i * math.pi / 16), raio * (math.sin(i * math.pi / 16) - 1))
                  for i in range(32)]
    return dict(modo="guarda", topo=topo, alto=alto, baixo=baixo, diametro=d, altura_secao=h,
                retangular=retangular, inicio=inicio, fim=fim, folga=folga, travessas=qt,
                alturas=[topo * i / (qt + 1) for i in range(1, qt + 1)],
                perfis={"barra": _perfil("Railing", pontos, raio)}, avisos=avisos)
