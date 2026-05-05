# 🚀 Automador de Gabarito (OMR System)

Este projeto é um sistema de Reconhecimento Óptico de Marcas (OMR) projetado para automatizar a correção de gabaritos de provas. Ele utiliza um servidor **Node.js** para a interface e gerenciamento de arquivos, e **Python (OpenCV)** para o processamento de imagem e detecção de respostas.

## 📋 Funcionalidades

-   **Correção de Perspectiva:** Ajusta automaticamente fotos tiradas em ângulos inclinados.
-   **Detecção de Grade Robusta:** Utiliza projeção de eixos para localizar as bolinhas, mesmo em fotos com ruído.
-   **Feedback Visual:** Gera uma imagem de saída marcando acertos (verde), erros (vermelho) e o que deveria ter sido marcado (laranja).
-   **Suporte a Master Key:** Permite comparar os resultados de um aluno com um gabarito mestre.
-   **Interface Web:** Interface simples para upload e visualização imediata dos resultados.

## 🛠️ Tecnologias Utilizadas

-   **Backend:** Node.js, Express, Multer
-   **Processamento de Imagem:** Python 3, OpenCV, NumPy
-   **Frontend:** HTML5, CSS3, JavaScript (Vanilla)

## 🔧 Instalação

Siga os passos abaixo para configurar o ambiente em sua máquina local.

### 1. Requisitos Prévios

Certifique-se de ter instalado:
-   [Node.js](https://nodejs.org/) (versão 14 ou superior)
-   [Python 3](https://www.python.org/)

### 2. Instalando Dependências do Node.js

No terminal, dentro da pasta raiz do projeto, execute:

```bash
npm install
```

Isso instalará os pacotes: `express`, `cors` e `multer`.

### 3. Instalando Dependências do Python

Certifique-se de ter o `pip` atualizado e instale as bibliotecas necessárias para o processamento de imagem:

```bash
pip install opencv-python numpy
```

---

## 🚀 Como Executar

### Iniciando o Servidor

Para rodar o projeto, utilize o comando:

```bash
node server.js
```

O servidor iniciará, por padrão, na porta `3010`. Você pode acessar a interface pelo navegador em:
`http://localhost:3010`

### Como usar

1.  **Gabarito Mestre:** Primeiro, faça o upload da folha que servirá como gabarito oficial para definir as respostas corretas.
2.  **Correção de Alunos:** Após definir o gabarito, faça o upload das folhas dos alunos. O sistema processará a imagem e retornará a nota e o feedback visual.

## 📁 Estrutura do Projeto

-   `server.js`: Servidor Express que gerencia as requisições e chama o script Python.
-   `scanner.py`: Script principal de visão computacional (OMR).
-   `public/`: Contém os arquivos estáticos da interface web (HTML, CSS, JS).
-   `uploads/`: Pasta onde as imagens enviadas são armazenadas temporariamente.

---

## 📝 Notas de Versão

-   **v2.0:** Implementação da metodologia de projeção de eixos XY para maior precisão em fotos de celular.
-   **Ajuste de Brilho:** Adicionado pré-processamento para lidar com sombras e baixa iluminação.

---
Desenvolvido com ❤️ para facilitar a vida de professores e educadores.
