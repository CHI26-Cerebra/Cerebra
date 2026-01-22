# Cerebra

This is the source code of our paper "Cerebra: Aligning Implicit Knowledge in Interactive SQL Authoring". Cerebra is an interactive NL-to-SQL tool that aligns implicit knowledge between users and LLMs during SQL authoring. It automatically retrieves implicit knowledge from historical SQL scripts based on user instructions, presents this knowledge in an interactive tree view for code review, and supports iterative refinement to improve generated scripts.

<img src="./public/Cerebra-Screenshot.png" />

## Environment for reference

- Hardware
  - Processor: 12th Gen Intel(R) Core(TM) i7-12700H   2.30 GHz
  - RAM: 16 GB
  - Operator System: Windows 11 64-bit, based on x64 processor
- Software
  - SQLGlot: >=26.3 (e.g. 26.3.8)
  - Typeguard: >=4 (e.g. 4.2.1)
  - (Optional) Conda version: >23.7 (e.g. 23.11.0)

## Environment setup (On Windows 11)

```bash

# Restart the terminal
cd cerebra
npm install

# Install packages for backend
conda install flask flask-cors
conda install python-dotenv
conda install sqlglot=26.3.8
conda install nanoid
conda install openai

```

## Environment setup (On Linux Ubuntu 22.04.3 LTS)

```bash
# Config nvm (https://github.com/nvm-sh/nvm)
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash

# Restart the terminal
cd cerebra
npm install

# Install packages for backend
conda install flask flask-cors
conda install python-dotenv
conda install sqlglot=26.3.8
conda install nanoid
conda install openai

```

## Project Setup

```sh
npm install
```

### Compile and Hot-Reload for Development

```sh
npm run dev
```

### Type-Check, Compile and Minify for Production

```sh
npm run build
```
