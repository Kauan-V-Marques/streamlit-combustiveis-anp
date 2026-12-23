"""Official schema of ANP's "Série Histórica de Preços de Combustíveis" (fuel price survey).

The raw files are published by ANP (Agência Nacional do Petróleo, Gás Natural e
Biocombustíveis) as semicolon-separated CSVs with Portuguese headers, decimal
commas and dd/mm/yyyy dates. Older files use slightly different headers
(e.g. ``Instalacao - Codigo`` instead of the address columns), so every known
variant is mapped to one canonical snake_case name here.
"""

from __future__ import annotations

# Header of the current official files, in the published order.
OFFICIAL_COLUMNS: list[str] = [
    "Regiao - Sigla",
    "Estado - Sigla",
    "Municipio",
    "Revenda",
    "CNPJ da Revenda",
    "Nome da Rua",
    "Numero Rua",
    "Complemento",
    "Bairro",
    "Cep",
    "Produto",
    "Data da Coleta",
    "Valor de Venda",
    "Valor de Compra",
    "Unidade de Medida",
    "Bandeira",
]

# Official header -> canonical column name.
COLUMN_MAP: dict[str, str] = {
    "Regiao - Sigla": "regiao",
    "Estado - Sigla": "uf",
    "Municipio": "municipio",
    "Revenda": "revenda",
    "CNPJ da Revenda": "cnpj",
    "Nome da Rua": "rua",
    "Numero Rua": "numero",
    "Complemento": "complemento",
    "Bairro": "bairro",
    "Cep": "cep",
    "Produto": "produto",
    "Data da Coleta": "data_coleta",
    "Valor de Venda": "valor_venda",
    "Valor de Compra": "valor_compra",
    "Unidade de Medida": "unidade",
    "Bandeira": "bandeira",
    # Header variants seen in older releases
    "Instalacao - Codigo": "cnpj",
    "Instalação - Código": "cnpj",
    "Região - Sigla": "regiao",
    "Município": "municipio",
    "Número Rua": "numero",
}

# Columns every file must have after renaming (the address ones are optional).
REQUIRED: list[str] = ["regiao", "uf", "municipio", "produto", "data_coleta", "valor_venda"]

# Final column order of the normalized dataset.
CANONICAL: list[str] = [
    "data_coleta",
    "regiao",
    "uf",
    "municipio",
    "revenda",
    "cnpj",
    "bairro",
    "cep",
    "produto",
    "bandeira",
    "valor_venda",
    "valor_compra",
    "unidade",
]

# Product names are normalized to these labels (ANP changed spelling over time).
PRODUCT_ALIASES: dict[str, str] = {
    "GASOLINA": "GASOLINA",
    "GASOLINA COMUM": "GASOLINA",
    "GASOLINA ADITIVADA": "GASOLINA ADITIVADA",
    "ETANOL": "ETANOL",
    "ETANOL HIDRATADO": "ETANOL",
    "DIESEL": "DIESEL",
    "OLEO DIESEL": "DIESEL",
    "ÓLEO DIESEL": "DIESEL",
    "DIESEL S10": "DIESEL S10",
    "OLEO DIESEL S10": "DIESEL S10",
    "ÓLEO DIESEL S10": "DIESEL S10",
    "DIESEL S50": "DIESEL S50",
    "GNV": "GNV",
    "GLP": "GLP",
}

# Unit of each product (GNV is sold per m³ and GLP per 13 kg cylinder).
PRODUCT_UNITS: dict[str, str] = {
    "GASOLINA": "R$ / litro",
    "GASOLINA ADITIVADA": "R$ / litro",
    "ETANOL": "R$ / litro",
    "DIESEL": "R$ / litro",
    "DIESEL S10": "R$ / litro",
    "DIESEL S50": "R$ / litro",
    "GNV": "R$ / m³",
    "GLP": "R$ / 13 kg",
}

REGIONS: dict[str, str] = {
    "N": "Norte",
    "NE": "Nordeste",
    "CO": "Centro-Oeste",
    "SE": "Sudeste",
    "S": "Sul",
}
