const express = require('express');
const multer = require('multer');
const path = require('path');
const { spawn } = require('child_process');
const fs = require('fs');
const cors = require('cors');

const app = express();
const port = 3010;

app.use(cors());
app.use(express.json());
app.use(express.static('public'));

// Configuração do Multer para upload
const storage = multer.diskStorage({
    destination: (req, file, cb) => {
        cb(null, 'uploads/');
    },
    filename: (req, file, cb) => {
        cb(null, Date.now() + path.extname(file.originalname));
    }
});
const upload = multer({ storage });

let masterKey = {};

// Rota para salvar o gabarito oficial
app.post('/api/master-key', upload.single('gabarito'), (req, res) => {
    if (!req.file) return res.status(400).json({ error: 'No file uploaded' });

    const outputFilename = `master_${Date.now()}.jpg`;
    const outputPath = path.join(__dirname, 'public', 'results', outputFilename);

    const scriptPath = path.join(__dirname, 'scanner.py');
    const pythonProcess = spawn('py', [`"${scriptPath}"`, `"${req.file.path}"`, `"${outputPath}"`], { shell: true });
    
    let dataString = '';
    let errorString = '';
    pythonProcess.stdout.on('data', (data) => { dataString += data.toString(); });
    pythonProcess.stderr.on('data', (data) => { errorString += data.toString(); });

    pythonProcess.on('close', (code) => {
        try {
            if (code !== 0) throw new Error(errorString || 'Processo Python encerrou com erro');
            const parsed = JSON.parse(dataString);
            if (parsed.error) throw new Error(parsed.error);
            masterKey = parsed;
            res.json({
                message: 'Gabarito mestre processado',
                masterKey,
                resultImage: `/results/${outputFilename}`
            });
        } catch (e) {
            console.error(e);
            res.status(500).json({ error: e.message });
        }
    });
});

// Rota para corrigir gabarito de aluno
app.post('/api/scan-student', upload.single('gabarito'), (req, res) => {
    if (!req.file) return res.status(400).json({ error: 'No file uploaded' });

    const outputFilename = `student_${Date.now()}.jpg`;
    const outputPath = path.join(__dirname, 'public', 'results', outputFilename);
    const masterKeyJson = JSON.stringify(masterKey);

    const scriptPath = path.join(__dirname, 'scanner.py');
    const pythonProcess = spawn('py', [`"${scriptPath}"`, `"${req.file.path}"`, `"${outputPath}"`, `"${masterKeyJson.replace(/"/g, '\\"')}"`], { shell: true });
    
    let dataString = '';
    let errorString = '';
    pythonProcess.stdout.on('data', (data) => { dataString += data.toString(); });
    pythonProcess.stderr.on('data', (data) => { errorString += data.toString(); });

    pythonProcess.on('close', (code) => {
        try {
            if (code !== 0) throw new Error(errorString);
            
            const studentAnswers = JSON.parse(dataString);
            if (studentAnswers.error) throw new Error(studentAnswers.error);

            let score = 0;
            const details = [];

            for (let q = 1; q <= 20; q++) {
                const correct = masterKey[q];
                const student = studentAnswers[q];
                const isCorrect = correct === student;
                if (isCorrect) score++;
                details.push({ question: q, correct, student, isCorrect });
            }

            res.json({
                studentName: req.body.studentName || 'Estudante',
                score,
                total: 20,
                details,
                resultImage: `/results/${outputFilename}`
            });
        } catch (e) {
            console.error(e);
            res.status(500).json({ error: e.message });
        }
    });
});

// Rota para processar PDF em lote
app.post('/api/scan-pdf', upload.single('pdf'), (req, res) => {
    if (!req.file) return res.status(400).json({ error: 'No PDF file uploaded' });

    const batchId = `batch_${Date.now()}`;
    const outputDir = path.join(__dirname, 'public', 'results', batchId);

    const scriptPath = path.join(__dirname, 'scanner_pdf.py');
    const pythonProcess = spawn('py', [`"${scriptPath}"`, `"${req.file.path}"`, `"${outputDir}"`], { shell: true });
    
    let errorString = '';
    pythonProcess.stderr.on('data', (data) => { errorString += data.toString(); });

    pythonProcess.on('close', (code) => {
        try {
            if (code !== 0) throw new Error(errorString);
            
            const relatorioPath = path.join(outputDir, 'relatorio.json');
            if (!fs.existsSync(relatorioPath)) throw new Error('Relatório não gerado');

            const relatorio = JSON.parse(fs.readFileSync(relatorioPath, 'utf8'));
            
            res.json({
                message: 'PDF processado com sucesso',
                batchId,
                resultados: relatorio.map(r => ({
                    ...r,
                    resultImage: `/results/${batchId}/aluno_${String(r.id_folha).padStart(2, '0')}_nota_${r.acertos}.jpg`
                })),
                masterImage: `/results/${batchId}/00_GABARITO_MESTRE.jpg`
            });
        } catch (e) {
            console.error(e);
            res.status(500).json({ error: 'Erro ao processar PDF: ' + e.message });
        }
    });
});

app.listen(port, () => {
    console.log(`Servidor rodando em http://localhost:${port}`);
});
