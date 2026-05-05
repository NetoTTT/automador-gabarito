"""
scanner_v2.py – OMR Nível ENEM (Projeção de Eixos XY)
Metodologia:
  1. Correção de Perspectiva.
  2. Filtro de Circularidade Severo.
  3. "Projeção de Eixos": Agrupa coordenadas X e Y para achar linhas e colunas.
     Isso destrói qualquer chance de ler texto ou cabeçalho por engano.
  4. Extração baseada nas interseções reais da grade.
"""

import cv2
import numpy as np
import json
import sys

# ══════════════════════════════════════════════
#  CONFIGURAÇÕES DE LAYOUT
# ══════════════════════════════════════════════
NUM_QUESTOES = 20
NUM_LINHAS_GRID = 10
NUM_COLUNAS_GRID = 10 # 5 A-E (Esquerda) + 5 A-E (Direita)
OPCOES =['A', 'B', 'C', 'D', 'E']

COLORS = {
    'correct': (0, 210, 0),      # Verde - Acertou
    'wrong':   (0, 0, 220),      # Vermelho - Errou
    'missed':  (0, 140, 255),    # Laranja - Era a certa
    'multi':   (0, 255, 255),    # Amarelo - Rasura/Dupla
    'master':  (180, 80, 0),     # Azul - Gabarito
}

# ══════════════════════════════════════════════
#  1. CORREÇÃO DE PERSPECTIVA
# ══════════════════════════════════════════════
def order_points(pts):
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def four_point_transform(image):
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edged = cv2.Canny(blurred, 50, 150)

    cnts, _ = cv2.findContours(edged.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cnts = sorted(cnts, key=cv2.contourArea, reverse=True)[:5]

    doc_cnt = None
    for c in cnts:
        if cv2.contourArea(c) < (h * w * 0.10): continue
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4:
            doc_cnt = approx
            break

    if doc_cnt is None:
        return image, gray

    pts = doc_cnt.reshape(4, 2)
    rect = order_points(pts)
    (tl, tr, br, bl) = rect

    widthA = np.linalg.norm(br - bl)
    widthB = np.linalg.norm(tr - tl)
    maxWidth = max(int(widthA), int(widthB))

    heightA = np.linalg.norm(tr - br)
    heightB = np.linalg.norm(tl - bl)
    maxHeight = max(int(heightA), int(heightB))

    dst = np.array([[0, 0], [maxWidth - 1, 0],
        [maxWidth - 1, maxHeight - 1],[0, maxHeight - 1]
    ], dtype="float32")

    M = cv2.getPerspectiveTransform(rect, dst)
    warped = cv2.warpPerspective(image, M, (maxWidth, maxHeight))
    warped_gray = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    
    return warped, warped_gray

# ══════════════════════════════════════════════
#  2. DETECÇÃO DE EIXOS DA GRADE (À PROVA DE FALHAS)
# ══════════════════════════════════════════════
def cluster_1d(pontos, tolerancia, min_votos):
    """Agrupa pontos próximos. Só retorna o centro se tiver muitos 'votos'"""
    if not pontos: return []
    pontos.sort()
    clusters =[]
    atual = [pontos[0]]
    
    for p in pontos[1:]:
        if p - np.mean(atual) <= tolerancia:
            atual.append(p)
        else:
            if len(atual) >= min_votos:
                clusters.append(int(np.mean(atual)))
            atual =[p]
    if len(atual) >= min_votos:
        clusters.append(int(np.mean(atual)))
    return clusters

def build_perfect_grid(gray):
    h, w = gray.shape[:2]
    
    # PADRONIZAÇÃO: Redimensiona internamente para detecção
    det_w = 1200 # Reduzi um pouco para ser mais rápido e focado
    scale = det_w / float(w)
    det_gray = cv2.resize(gray, (0,0), fx=scale, fy=scale)
    dh, dw = det_gray.shape[:2]

    # FILTRO DE REGIÃO: Ignora apenas 10% (mais seguro para fotos não centralizadas)
    roi_top = int(dh * 0.10)
    det_gray = det_gray[roi_top:, :]

    # LIMPEZA DE RUÍDO: Desfoque + Threshold + Morfologia (Cimento Digital)
    blurred = cv2.GaussianBlur(det_gray, (5, 5), 0)
    thresh = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 10
    )
    
    # Fecha pequenos buracos na pintura da bolinha e remove ruído do papel
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    pts_x, pts_y, radii = [], [],[]

    for c in cnts:
        area = cv2.contourArea(c)
        # Faixa de área adaptada para 1200px
        if 100 < area < 1500: 
            x, y, bw, bh = cv2.boundingRect(c)
            ar = bw / float(bh)
            
            peri = cv2.arcLength(c, True)
            if peri == 0: continue
            circularity = 4 * np.pi * (area / (peri * peri))

            # Relaxado: aceita formas mais ovais (comum em fotos inclinadas)
            if 0.60 <= ar <= 1.60 and circularity > 0.65:
                pts_x.append((x + bw//2) / scale)
                pts_y.append(((y + bh//2) + roi_top) / scale)
                radii.append((max(bw, bh)//2) / scale)

    if len(pts_x) < 30:
        return None, None, None

    # Tolerância maior para fotos (25 pixels na escala de 1200px)
    x_lines = cluster_1d(pts_x, tolerancia=25, min_votos=4)
    y_lines = cluster_1d(pts_y, tolerancia=25, min_votos=6)

    if len(y_lines) > NUM_LINHAS_GRID:
        y_lines = y_lines[-NUM_LINHAS_GRID:]

    # Aplica sempre: encontra o maior gap para separar bloco esq. do dir.
    # Os rótulos "1-10" e "11-20" ficam à ESQUERDA de cada bloco → pegar os 5 mais à direita de cada grupo elimina esses fantasmas.
    if len(x_lines) >= NUM_COLUNAS_GRID:
        gaps = [(x_lines[i+1] - x_lines[i], i) for i in range(len(x_lines) - 1)]
        split = max(gaps, key=lambda g: g[0])[1]
        left_cols  = x_lines[:split + 1]
        right_cols = x_lines[split + 1:]
        if len(left_cols) >= 5 and len(right_cols) >= 5:
            x_lines = left_cols[-5:] + right_cols[-5:]

    if len(y_lines) != NUM_LINHAS_GRID or len(x_lines) != NUM_COLUNAS_GRID:
        return None, None, None

    return x_lines, y_lines, int(np.median(radii))

# ══════════════════════════════════════════════
#  3. SCORE DE PREENCHIMENTO PROFISSIONAL
# ══════════════════════════════════════════════
def bubble_score(gray, cx, cy, r):
    mask = np.zeros(gray.shape, dtype="uint8")
    # Circulo levemente menor para não pegar a linha impressa da bolinha
    cv2.circle(mask, (cx, cy), int(r * 0.65), 255, -1)
    
    pixels = gray[mask == 255]
    if len(pixels) == 0: return 0

    mean = np.mean(pixels)
    # Score é baseado no quão escuro o interior está. Fundo branco ~ 230. Marcado ~ 80.
    # 255 - mean inverte: Marcado ganha score alto. Branco ganha score baixo.
    return float(255 - mean)

# ══════════════════════════════════════════════
#  4. PRÉ-PROCESSAMENTO (AUTO-BRILHO)
# ══════════════════════════════════════════════
def adjust_brightness(img):
    # Aumenta o brilho levemente (beta) e o contraste (alpha)
    # alpha=1.1 (10% mais contraste), beta=15 (brilho)
    return cv2.convertScaleAbs(img, alpha=1.1, beta=15)

# ══════════════════════════════════════════════
#  5. PROCESSAMENTO PRINCIPAL
# ══════════════════════════════════════════════
def process_gabarito(image_path, output_path, master_key=None):
    img_orig = cv2.imread(image_path)
    if img_orig is None: return {"error": "Falha ao carregar imagem."}

    img_orig = adjust_brightness(img_orig)

    rotations = [
        None,
        cv2.ROTATE_90_CLOCKWISE,
        cv2.ROTATE_180,
        cv2.ROTATE_90_COUNTERCLOCKWISE,
    ]

    img = gray = x_lines = y_lines = avg_r = None
    for rot in rotations:
        candidate = cv2.rotate(img_orig, rot) if rot is not None else img_orig.copy()
        warped, warped_gray = four_point_transform(candidate)
        xl, yl, r = build_perfect_grid(warped_gray)
        if xl is not None:
            img, gray, x_lines, y_lines, avg_r = warped, warped_gray, xl, yl, r
            break

    if x_lines is None:
        return {"error": "A grade do gabarito não foi localizada. Tente melhorar a foto (iluminação, inclinação ou enquadramento)."}

    answers = {}
    
    for q_idx in range(NUM_QUESTOES):
        q_num = q_idx + 1
        
        # Lógica de blocos: 1-10 esquerda, 11-20 direita
        if q_num <= 10:
            row = q_num - 1
            cols = range(0, 5) 
        else:
            row = (q_num - 11)
            cols = range(5, 10) 

        cy = y_lines[row]
        
        scores = []
        bubbles_coords =[]
        for c_idx in cols:
            cx = x_lines[c_idx]
            sc = bubble_score(gray, cx, cy, avg_r)
            scores.append(sc)
            bubbles_coords.append((cx, cy))

        best_score = max(scores)
        best_idx = scores.index(best_score)
        
        sorted_scores = sorted(scores)
        second_best = sorted_scores[-2]
        
        # Média de luminosidade das 3 alternativas vazias dessa mesma questão
        avg_empty = np.mean(sorted_scores[:3]) 
        
        # Limiar de corte: deve ser muito mais escuro que a bolinha vazia
        threshold = avg_empty + 35 

        if best_score < threshold:
            resposta = '?' 
        elif second_best > threshold and (best_score - second_best < 25):
            resposta = 'MULTI' # Duas bolhas bem escuras e pontuação próxima
        else:
            resposta = OPCOES[best_idx]

        answers[str(q_num)] = resposta

        # DESENHO DE FEEDBACK (Agora vai desenhar exatamente na grade)
        if master_key is not None:
            correct_opt = master_key.get(str(q_num))
            
            if resposta == 'MULTI' or resposta == '?':
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['multi'], 3)
                if correct_opt in OPCOES:
                    ci = OPCOES.index(correct_opt)
                    cv2.circle(img, bubbles_coords[ci], avg_r+2, COLORS['missed'], 3)

            elif resposta == correct_opt:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['correct'], -1)
            else:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['wrong'], -1)
                if correct_opt in OPCOES:
                    ci = OPCOES.index(correct_opt)
                    cv2.circle(img, bubbles_coords[ci], avg_r+2, COLORS['missed'], 3)
        else:
            if resposta in OPCOES:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['master'], 2)

    cv2.imwrite(output_path, img)
    return answers

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(json.dumps({"error": "Uso: python scanner_v2.py <img_in> <img_out> [gabarito_json]"}))
        sys.exit(1)

    img_path   = sys.argv[1]
    out_path   = sys.argv[2]
    master_key = None
    if len(sys.argv) > 3 and sys.argv[3].strip():
        try:
            master_key = json.loads(sys
            .argv[3])
        except Exception as e:
            # Se falhar ao ler o JSON, continua sem master_key
            pass

    result = process_gabarito(img_path, out_path, master_key)
    print(json.dumps(result, indent=2))