"""
scanner_pdf.py – OMR Nível ENEM (O Divisor de Mosaicos)
Metodologia:
  1. Varredura por Clusters (DBSCAN) para encontrar múltiplas provas grudadas.
  2. Fatiamento Geométrico (Voronoi) para cortar mosaicos sem bordas visíveis.
  3. Auto-Rotação (Em pé / Cabeça pra baixo).
  4. Extração do Gabarito Mestre na 1ª folha.
"""

import cv2
import numpy as np
import fitz  # PyMuPDF
import json
import os
import sys
from sklearn.cluster import DBSCAN

# ══════════════════════════════════════════════
#  CONFIGURAÇÕES DE LAYOUT
# ══════════════════════════════════════════════
NUM_QUESTOES = 20
NUM_LINHAS_GRID = 10
NUM_COLUNAS_GRID = 10
OPCOES = ['A', 'B', 'C', 'D', 'E']

COLORS = {
    'correct': (0, 210, 0),      
    'wrong':   (0, 0, 220),      
    'missed':  (0, 140, 255),    
    'multi':   (0, 255, 255),    
    'master':  (180, 80, 0),     
}

# ══════════════════════════════════════════════
#  1. DETECÇÃO DA GRADE DE RESPOSTAS
# ══════════════════════════════════════════════
def cluster_1d(pontos, tolerancia, min_votos):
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
            atual = [p]
    if len(atual) >= min_votos:
        clusters.append(int(np.mean(atual)))
    return clusters

def build_perfect_grid(gray):
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12
    )

    cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    pts_x, pts_y, radii = [], [],[]

    for c in cnts:
        area = cv2.contourArea(c)
        if 20 < area < 4000:
            x, y, w, h = cv2.boundingRect(c)
            ar = w / float(h)
            peri = cv2.arcLength(c, True)
            if peri == 0: continue
            circularity = 4 * np.pi * (area / (peri * peri))

            if 0.8 <= ar <= 1.2 and circularity > 0.80:
                pts_x.append(x + w//2)
                pts_y.append(y + h//2)
                radii.append(max(w, h)//2)

    if len(pts_x) < 30: return None, None, None

    x_lines = cluster_1d(pts_x, tolerancia=15, min_votos=4)
    y_lines = cluster_1d(pts_y, tolerancia=15, min_votos=6)

    if len(y_lines) > NUM_LINHAS_GRID: y_lines = y_lines[-NUM_LINHAS_GRID:]
    if len(x_lines) > NUM_COLUNAS_GRID: x_lines = x_lines[:NUM_COLUNAS_GRID]

    if len(y_lines) != NUM_LINHAS_GRID or len(x_lines) != NUM_COLUNAS_GRID:
        return None, None, None 

    return x_lines, y_lines, int(np.median(radii))

def bubble_score(gray, cx, cy, r):
    mask = np.zeros(gray.shape, dtype="uint8")
    cv2.circle(mask, (cx, cy), int(r * 0.65), 255, -1)
    pixels = gray[mask == 255]
    if len(pixels) == 0: return 0
    mean = np.mean(pixels)
    return float(255 - mean)


# ══════════════════════════════════════════════
#  2. O DIVISOR DE MOSAICOS (MAGIA NEGRA)
# ══════════════════════════════════════════════
def extract_sheets_from_image(image):
    """Localiza e fatia provas coladas digitalmente sem bordas usando DBSCAN."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    thresh = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 8
    )

    cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    pts = []
    radii =[]
    for c in cnts:
        area = cv2.contourArea(c)
        if 10 < area < 5000: # Suporta resoluções variadas no mosaico
            x, y, w, h = cv2.boundingRect(c)
            ar = w / float(h)
            peri = cv2.arcLength(c, True)
            if peri == 0: continue
            circularity = 4 * np.pi * (area / (peri * peri))

            if 0.70 <= ar <= 1.35 and circularity > 0.75:
                pts.append([x + w//2, y + h//2])
                radii.append(max(w, h)//2)

    if len(pts) < 20:
        return[image] # Retorna a própria imagem se não achou bolhas suficientes

    avg_r = np.median(radii)

    # Agrupa bolhas próximas. Se a distância for muito grande, é outra folha.
    eps = avg_r * 18 
    clustering = DBSCAN(eps=eps, min_samples=15).fit(pts)

    labels = clustering.labels_
    unique_labels = set(labels) - {-1} # Ignora ruídos (-1)

    # Se só tem 1 prova, já retorna
    if len(unique_labels) <= 1:
        return [image]

    # Descobre o centro (cx, cy) de cada prova no mosaico
    h, w = image.shape[:2]
    centers =[]
    for label in unique_labels:
        cluster_pts = np.array([pts[i] for i in range(len(pts)) if labels[i] == label])
        cx = np.mean(cluster_pts[:, 0])
        cy = np.mean(cluster_pts[:, 1])
        centers.append((cx, cy))

    # Ordena as provas em Ordem de Leitura (Esquerda pra direita, cima pra baixo)
    centers_with_idx =[(cx, cy, i) for i, (cx, cy) in enumerate(centers)]
    centers_with_idx.sort(key=lambda item: item[1]) # Ordena por Y
    
    rows =[]
    if centers_with_idx:
        current_row = [centers_with_idx[0]]
        for item in centers_with_idx[1:]:
            if abs(item[1] - current_row[-1][1]) < h * 0.15: # Mesma linha visual
                current_row.append(item)
            else:
                current_row.sort(key=lambda x: x[0]) # Ordena a linha pelo X
                rows.extend(current_row)
                current_row =[item]
        current_row.sort(key=lambda x: x[0])
        rows.extend(current_row)

    # Fatiamento Voronoi (Corta a imagem na exata metade entre as provas)
    sheets =[]
    for cx_i, cy_i, i in rows:
        x_min, x_max = 0, w
        y_min, y_max = 0, h

        for cx_j, cy_j, j in rows:
            if i == j: continue

            dx = cx_j - cx_i
            dy = cy_j - cy_i

            # Avalia se a vizinha está na horizontal ou na vertical
            if abs(dx) > abs(dy):
                mid_x = int((cx_i + cx_j) / 2)
                if dx > 0: x_max = min(x_max, mid_x) # Vizinha à direita, corta o max
                else:      x_min = max(x_min, mid_x) # Vizinha à esquerda, corta o min
            else:
                mid_y = int((cy_i + cy_j) / 2)
                if dy > 0: y_max = min(y_max, mid_y) # Vizinha abaixo
                else:      y_min = max(y_min, mid_y) # Vizinha acima

        # Extrai o retalho fatiado perfeitamente
        slice_img = image[y_min:y_max, x_min:x_max]
        
        # Garante que as imagens deitadas fiquem em pé
        h_s, w_s = slice_img.shape[:2]
        if w_s > h_s:
            slice_img = cv2.rotate(slice_img, cv2.ROTATE_90_COUNTERCLOCKWISE)
            
        sheets.append(slice_img)

    return sheets


# ══════════════════════════════════════════════
#  3. CORREÇÃO DA FOLHA RECORTADA
# ══════════════════════════════════════════════
def process_single_sheet(img, master_key=None):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    x_lines, y_lines, avg_r = build_perfect_grid(gray)
    
    # Se a prova estiver de cabeça para baixo, gira 180 e tenta salvar.
    if x_lines is None:
        img = cv2.rotate(img, cv2.ROTATE_180)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        x_lines, y_lines, avg_r = build_perfect_grid(gray)
        
        if x_lines is None:
            return None, {"error": "Grade não localizada."}

    answers = {}
    for q_idx in range(NUM_QUESTOES):
        q_num = q_idx + 1
        row = q_num - 1 if q_num <= 10 else (q_num - 11)
        cols = range(0, 5) if q_num <= 10 else range(5, 10) 

        cy = y_lines[row]
        scores, bubbles_coords = [],[]
        
        for c_idx in cols:
            cx = x_lines[c_idx]
            sc = bubble_score(gray, cx, cy, avg_r)
            scores.append(sc)
            bubbles_coords.append((cx, cy))

        best_score = max(scores)
        best_idx = scores.index(best_score)
        sorted_scores = sorted(scores)
        second_best = sorted_scores[-2]
        avg_empty = np.mean(sorted_scores[:3]) 
        
        threshold = avg_empty + 30 

        if best_score < threshold: resposta = '?' 
        elif second_best > threshold and (best_score - second_best < 25): resposta = 'MULTI'
        else: resposta = OPCOES[best_idx]

        answers[str(q_num)] = resposta

        if master_key is not None:
            correct_opt = master_key.get(str(q_num))
            if resposta == 'MULTI' or resposta == '?':
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['multi'], 3)
                if correct_opt in OPCOES: cv2.circle(img, bubbles_coords[OPCOES.index(correct_opt)], avg_r+2, COLORS['missed'], 3)
            elif resposta == correct_opt:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['correct'], -1)
            else:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['wrong'], -1)
                if correct_opt in OPCOES: cv2.circle(img, bubbles_coords[OPCOES.index(correct_opt)], avg_r+2, COLORS['missed'], 3)
        else:
            if resposta in OPCOES:
                cv2.circle(img, bubbles_coords[best_idx], avg_r+2, COLORS['master'], 2)

    return img, answers


def adjust_brightness(img):
    return cv2.convertScaleAbs(img, alpha=1.1, beta=15)

# ══════════════════════════════════════════════
#  4. PIPELINE DO PDF
# ══════════════════════════════════════════════
def process_full_pdf(pdf_path, output_dir):
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    doc = fitz.open(pdf_path)
    master_key = None
    resultados_gerais =[]
    folha_count = 1

    print(f"📄 Abrindo PDF com {len(doc)} páginas...")

    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        # DPI alto pra não perder qualidade na quebra do mosaico
        pix = page.get_pixmap(dpi=300) 
        
        img_np = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
        if pix.n == 4: img_np = cv2.cvtColor(img_np, cv2.COLOR_BGRA2BGR)
        elif pix.n == 3: img_np = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)

        # Auto-Brilho
        img_np = adjust_brightness(img_np)

        print(f"🔍 Analisando página {page_num + 1}...")
        sheets = extract_sheets_from_image(img_np)
        print(f"   🔪 Fatiou em {len(sheets)} prova(s) a página {page_num + 1}.")

        for sheet in sheets:
            if master_key is None:
                img_result, answers = process_single_sheet(sheet, master_key=None)
                if img_result is not None:
                    master_key = answers
                    out_name = os.path.join(output_dir, f"00_GABARITO_MESTRE.jpg")
                    cv2.imwrite(out_name, img_result)
                    print(f"   ✅ GABARITO MESTRE registrado.")
            else:
                img_result, answers = process_single_sheet(sheet, master_key=master_key)
                if img_result is not None:
                    acertos = sum(1 for q, ans in answers.items() if ans == master_key.get(q))
                    nota = f"{acertos}/{NUM_QUESTOES}"
                    
                    out_name = os.path.join(output_dir, f"aluno_{folha_count:02d}_nota_{acertos}.jpg")
                    cv2.imwrite(out_name, img_result)
                    
                    resultados_gerais.append({
                        "id_folha": folha_count,
                        "acertos": acertos,
                        "respostas": answers
                    })
                    print(f"   ✔️ Aluno {folha_count:02d} corrigido! Nota: {nota}")
                    folha_count += 1
                else:
                    print(f"   ❌ Erro ao ler a folha do aluno {folha_count}.")

    print("\n🚀 CORREÇÃO CONCLUÍDA!")
    return resultados_gerais

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso: python scanner_pdf.py <pdf_in> <pasta_saida>")
        sys.exit(1)

    pdf_in = sys.argv[1]
    pasta_saida = sys.argv[2]
    
    resultados = process_full_pdf(pdf_in, pasta_saida)
    with open(os.path.join(pasta_saida, "relatorio.json"), "w") as f:
        json.dump(resultados, f, indent=4)