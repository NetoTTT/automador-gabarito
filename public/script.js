let currentStep = 1;
let currentMode = 'photo'; // 'photo' ou 'pdf'
let lastMasterImageUrl = '';
let currentMasterDetails = [];

function nextStep(step) {
    document.getElementById(`step-${currentStep}`).classList.remove('active');
    document.getElementById(`step-${step}`).classList.add('active');
    currentStep = step;
}

function prevStep(step) {
    document.getElementById(`step-${currentStep}`).classList.remove('active');
    document.getElementById(`step-${step}`).classList.add('active');
    currentStep = step;
}

function setMode(mode) {
    currentMode = mode;
    document.querySelectorAll('.mode-btn').forEach(btn => btn.classList.remove('active'));
    document.getElementById(`mode-${mode}`).classList.add('active');

    if (mode === 'photo') {
        document.getElementById('photo-flow-step-2').classList.remove('hidden');
        document.getElementById('pdf-flow-step-2').classList.add('hidden');
    } else {
        document.getElementById('photo-flow-step-2').classList.add('hidden');
        document.getElementById('pdf-flow-step-2').classList.remove('hidden');
    }
}

// Upload Area Handlers
const masterUpload = document.getElementById('master-upload');
const masterInput = document.getElementById('master-file');
const studentUpload = document.getElementById('student-upload');
const studentInput = document.getElementById('student-file');
const pdfUpload = document.getElementById('pdf-upload');
const pdfInput = document.getElementById('pdf-file');

masterUpload.addEventListener('click', () => masterInput.click());
studentUpload.addEventListener('click', () => studentInput.click());
pdfUpload.addEventListener('click', () => pdfInput.click());

// Drag and Drop implementation
function initDragAndDrop(area, input, callback) {
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        area.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
        }, false);
    });

    ['dragenter', 'dragover'].forEach(eventName => {
        area.addEventListener(eventName, () => area.classList.add('drag-active'), false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        area.addEventListener(eventName, () => area.classList.remove('drag-active'), false);
    });

    area.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        input.files = files;
        
        // Disparar o evento 'change' manualmente para reaproveitar a lógica existente
        const event = new Event('change', { bubbles: true });
        input.dispatchEvent(event);
        
        if (callback) callback(files);
    }, false);
}

initDragAndDrop(masterUpload, masterInput);
initDragAndDrop(pdfUpload, pdfInput);
initDragAndDrop(studentUpload, studentInput);

masterInput.addEventListener('change', function() {
    if (this.files[0]) {
        document.getElementById('master-preview').innerHTML = `Arquivo: ${this.files[0].name}`;
    }
});

pdfInput.addEventListener('change', function() {
    if (this.files[0]) {
        document.getElementById('pdf-preview').innerHTML = `Arquivo: ${this.files[0].name}`;
    }
});

async function processMain() {
    if (currentMode === 'photo') {
        await processMaster();
    } else {
        await processPDF();
    }
}

async function processMaster() {
    const file = masterInput.files[0];
    if (!file) return alert('Selecione uma imagem do gabarito oficial');

    showLoader('Processando gabarito mestre...');
    const formData = new FormData();
    formData.append('gabarito', file);

    try {
        const response = await fetch('/api/master-key', {
            method: 'POST',
            body: formData
        });
        const result = await response.json();
        if (result.error) throw new Error(result.error);
        
        lastMasterImageUrl = result.resultImage;
        currentMasterDetails = Object.entries(result.masterKey).map(([q, ans]) => ({
            question: q,
            correct: ans,
            student: ans,
            isCorrect: true
        }));

        document.getElementById('master-confirmed-area').classList.remove('hidden');
        nextStep(3);
    } catch (e) {
        alert('Erro ao processar: ' + e.message);
    } finally {
        hideLoader();
    }
}

async function processPDF() {
    const file = pdfInput.files[0];
    if (!file) return alert('Selecione o arquivo PDF');

    showLoader('Processando PDF em lote... Isso pode levar alguns segundos.');
    const formData = new FormData();
    formData.append('pdf', file);

    try {
        const response = await fetch('/api/scan-pdf', {
            method: 'POST',
            body: formData
        });
        const result = await response.json();
        if (result.error) throw new Error(result.error);
        
        // Limpa tabela anterior
        document.getElementById('results-body').innerHTML = '';
        
        // Adiciona resultados do lote na tabela
        result.resultados.forEach(res => {
            addResultRow({
                studentName: `Folha ${res.id_folha}`,
                score: res.acertos,
                total: 20,
                resultImage: res.resultImage
            });
        });

        alert('Processamento em lote concluído!');
        nextStep(3);
    } catch (e) {
        alert('Erro ao processar PDF: ' + e.message);
    } finally {
        hideLoader();
    }
}

studentInput.addEventListener('change', async function() {
    const files = Array.from(this.files);
    if (files.length === 0) return;

    for (const file of files) {
        await processStudent(file);
    }
});

async function processStudent(file) {
    const formData = new FormData();
    formData.append('gabarito', file);
    formData.append('studentName', file.name.split('.')[0]);

    const resultsBody = document.getElementById('results-body');
    const row = document.createElement('tr');
    row.innerHTML = `
        <td>${file.name}</td>
        <td class="status-loading">Processando...</td>
        <td>-</td>
        <td>-</td>
    `;
    resultsBody.prepend(row);

    try {
        const response = await fetch('/api/scan-student', {
            method: 'POST',
            body: formData
        });
        const result = await response.json();

        if (!response.ok || result.error) {
            throw new Error(result.error || `HTTP ${response.status}`);
        }

        row.innerHTML = `
            <td>${result.studentName}</td>
            <td>${result.score} / ${result.total}</td>
            <td><span class="status-badge status-success">Corrigido</span></td>
            <td><button class="btn-view" onclick='openModal("${result.resultImage}", ${JSON.stringify(result.details)})'>Ver Correção</button></td>
        `;
    } catch (e) {
        row.innerHTML = `
            <td>${file.name}</td>
            <td colspan="2" style="color:#e74c3c">Erro: ${e.message}</td>
            <td>-</td>
        `;
    }
}

function addResultRow(result) {
    const resultsBody = document.getElementById('results-body');
    const row = document.createElement('tr');
    row.innerHTML = `
        <td>${result.studentName}</td>
        <td>${result.score} / ${result.total}</td>
        <td><span class="status-badge status-success">Corrigido</span></td>
        <td><button class="btn-view" onclick='openModal("${result.resultImage}", ${JSON.stringify(result.details || [])})'>Ver Correção</button></td>
    `;
    resultsBody.appendChild(row);
}

function showLoader(text = 'Processando...') { 
    document.querySelector('#loader p').innerText = text;
    document.getElementById('loader').classList.remove('hidden'); 
}
function hideLoader() { document.getElementById('loader').classList.add('hidden'); }

function openModal(imageSrc, details) {
    document.getElementById('modal-student-image').src = imageSrc;
    document.getElementById('modal-master-image').src = lastMasterImageUrl || imageSrc;
    
    const detailsContainer = document.getElementById('modal-details');
    if (details && details.length > 0) {
        let html = `
            <table class="comparison-table">
                <thead>
                    <tr>
                        <th>Questão</th>
                        <th>Gabarito Mestre</th>
                        <th>Detectado</th>
                        <th>Resultado</th>
                    </tr>
                </thead>
                <tbody>
        `;
        
        details.forEach(d => {
            const statusClass = d.isCorrect ? 'text-success' : 'text-danger';
            const statusIcon = d.isCorrect ? '✓' : '✗';
            html += `
                <tr>
                    <td>${d.question}</td>
                    <td class="font-bold">${d.correct}</td>
                    <td class="${statusClass}">${d.student}</td>
                    <td class="${statusClass}">${statusIcon}</td>
                </tr>
            `;
        });
        
        html += '</tbody></table>';
        detailsContainer.innerHTML = html;
    } else {
        detailsContainer.innerHTML = '<p>Detalhes de conferência não disponíveis para este modo.</p>';
    }
    
    document.getElementById('image-modal').classList.remove('hidden');
}

function closeModal() {
    document.getElementById('image-modal').classList.add('hidden');
}

function viewMasterImage() {
    if (lastMasterImageUrl) {
        openModal(lastMasterImageUrl, currentMasterDetails);
    }
}
