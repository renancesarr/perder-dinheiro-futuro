# Installation Guide - L-Score Trading Strategy

## Pré-requisitos

Antes de começar, certifique-se de ter instalado:

- **Python 3.9+** (recomendado Python 3.10 ou superior)
- **Docker** e **Docker Compose** (para PostgreSQL)
- **Git** (para clonar o repositório)
- **pip** ou **Poetry** (gerenciador de dependências)

### Verificando Versões

```bash
python --version  # Deve ser 3.9+
docker --version
docker-compose --version
git --version
```

## Passo a Passo de Instalação

### 1. Clonar o Repositório

```bash
cd /workspace
git clone <repository-url> .
cd /workspace
```

### 2. Criar Ambiente Virtual

#### Opção A: Usando venv (recomendado)

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# ou
venv\Scripts\activate  # Windows
```

#### Opção B: Usando Poetry

```bash
curl -sSL https://install.python-poetry.org | python3 -
poetry install
```

### 3. Instalar Dependências

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Ou se usando Poetry:

```bash
poetry install
```

### Dependências Principais

- `polars` - Processamento de dados
- `duckdb` - Banco de dados analítico
- `asyncpg` - Cliente PostgreSQL assíncrono
- `pydantic` - Validação de dados
- `pydantic-settings` - Configurações via ambiente
- `numpy` - Computação numérica
- `pandas` - Análise de dados (opcional)

## Configuração do Banco de Dados

### 1. Subir PostgreSQL com Docker

```bash
docker-compose up -d postgres
```

### 2. Verificar Status

```bash
docker-compose ps
```

### 3. Acessar PostgreSQL (opcional)

```bash
docker-compose exec postgres psql -U lscore_user -d lscore_db
```

### 4. Executar Scripts de Inicialização

Os scripts de inicialização do banco são executados automaticamente na primeira vez que o container é iniciado. Eles estão localizados em:

```
./docker/init-scripts/
```

## Configuração de Variáveis de Ambiente

### 1. Copiar Template

```bash
cp .env.example .env
```

### 2. Editar .env

Abra o arquivo `.env` e configure as variáveis conforme necessário:

```bash
# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=lscore_user
POSTGRES_PASSWORD=sua_senha_segura
POSTGRES_DB=lscore_db

# Binance API (obtenha em https://www.binance.com/en/my/settings/api-management)
BINANCE_API_KEY=sua_api_key
BINANCE_API_SECRET=sua_api_secret

# Estratégia
STRATEGY_BASE_VALUE=100
STRATEGY_LEVERAGE=10
STRATEGY_EXECUTION_INTERVAL=300

# Logging
LOG_LEVEL=INFO
LOG_FILE=/var/log/lscore/strategy.log
```

### 3. Carregar Variáveis

```bash
source .env
# ou
export $(cat .env | xargs)
```

## Instruções para Obter Chaves de API da Binance

### 1. Criar Conta Binance

1. Acesse https://www.binance.com
2. Crie uma conta ou faça login
3. Complete a verificação KYC (se necessário)

### 2. Gerar Chaves API

1. Vá para **Profile** → **API Management**
2. Clique em **Create API**
3. Escolha **System Generated**
4. Dê um nome para sua API (ex: "L-Score Strategy")
5. Complete a verificação de segurança

### 3. Configurar Permissões

Para backtesting (somente leitura):
- ✅ Enable Reading
- ❌ Disable Spot & Margin Trading
- ❌ Disable Futures Trading

Para trading real (cuidado!):
- ✅ Enable Reading
- ✅ Enable Spot & Margin Trading (se necessário)
- ❌ Disable Withdrawals (RECOMENDADO por segurança)

### 4. Restringir por IP (Recomendado)

1. Em **API Management**, clique em **Edit** na sua API
2. Adicione os IPs permitidos:
   - IP do seu servidor
   - IP da sua máquina local (para desenvolvimento)

### 5. Salvar Credenciais

Guarde suas chaves em local seguro:
- **API Key**: String pública (ex: `xYz123...`)
- **Secret Key**: String privada (MOSTRADA APENAS UMA VEZ!)

**⚠️ NUNCA compartilhe sua Secret Key ou a commit no Git!**

## Verificação da Instalação

### 1. Testar Conexão PostgreSQL

```bash
docker-compose exec postgres pg_isready -U lscore_user -d lscore_db
```

### 2. Testar Importação dos Módulos

```bash
python -c "from src.strategy.entry_engine import EntryTriggerEngine; print('OK')"
python -c "from src.backtest.engine import BacktestEngine; print('OK')"
```

### 3. Rodar Backtest de Exemplo

```bash
python src/backtest/run_backtest.py --symbol BTCUSDT --days 7
```

## Troubleshooting

### Erro: ModuleNotFoundError

```bash
pip install -r requirements.txt
# ou
poetry install
```

### Erro: Connection refused (PostgreSQL)

```bash
# Verificar se container está rodando
docker-compose ps

# Reiniciar container
docker-compose restart postgres

# Verificar logs
docker-compose logs postgres
```

### Erro: Permission denied (Docker)

```bash
sudo usermod -aG docker $USER
newgrp docker
```

### Erro: Binance API Invalid

1. Verifique se as chaves estão corretas no `.env`
2. Confirme se as permissões estão habilitadas
3. Verifique restrições de IP
4. Teste conexão manual:

```bash
curl https://api.binance.com/api/v3/time
```

## Próximos Passos

Após instalar:

1. Leia o **BACKTEST_GUIDE.md** para aprender a rodar backtests
2. Consulte o **RELEASE_NOTES.md** para entender a arquitetura
3. Execute seu primeiro backtest seguindo os exemplos

---

**Documentação atualizada:** $(date)
**Versão do projeto:** 1.0.0
