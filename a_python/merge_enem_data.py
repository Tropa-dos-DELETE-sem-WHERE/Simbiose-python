#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script pra consolidar microdados do ENEM 2024 com o Censo Escolar.
"""

import argparse
import sys
from pathlib import Path
import pandas as pd


# Colunas do ENEM
COLUNAS_ENEM = [
    'NU_INSCRICAO', 'NU_ANO', 'CO_ESCOLA', 'TP_ESCOLA', 'TP_ENSINO',
    'TP_PRESENCA_CN', 'TP_PRESENCA_CH', 'TP_PRESENCA_LC', 'TP_PRESENCA_MT',
    'NU_NOTA_CN', 'NU_NOTA_CH', 'NU_NOTA_LC', 'NU_NOTA_MT', 'NU_NOTA_REDACAO',
    'CO_PROVA_CN', 'CO_PROVA_CH', 'CO_PROVA_LC', 'CO_PROVA_MT',
    'TX_RESPOSTAS_CN', 'TX_RESPOSTAS_CH', 'TX_RESPOSTAS_LC', 'TX_RESPOSTAS_MT',
    'TP_LINGUA', 'TX_GABARITO_CN', 'TX_GABARITO_CH', 'TX_GABARITO_LC', 'TX_GABARITO_MT',
    'TP_STATUS_REDACAO', 'NU_NOTA_COMP1', 'NU_NOTA_COMP2', 'NU_NOTA_COMP3', 
    'NU_NOTA_COMP4', 'NU_NOTA_COMP5',
]

# Colunas do Censo
COLUNAS_CENSO = [
    'CO_ENTIDADE', 'NO_ENTIDADE', 'NO_REGIAO', 'CO_REGIAO', 'NO_UF', 'SG_UF', 
    'CO_UF', 'NO_MUNICIPIO', 'CO_MUNICIPIO', 'NO_BAIRRO', 'DS_ENDERECO',
    'TP_DEPENDENCIA', 'TP_LOCALIZACAO',
]


def resolver_caminho(caminho, dir_script):
    """Tenta achar o arquivo em vários lugares possíveis"""
    candidato = Path(caminho).expanduser()
    
    if candidato.is_absolute():
        return candidato

    # Tenta relativo ao diretório atual
    candidato1 = (Path.cwd() / candidato).resolve()
    if candidato1.exists():
        return candidato1

    # Tenta relativo ao script
    candidato2 = (dir_script / candidato).resolve()
    if candidato2.exists():
        return candidato2

    # Tenta um nível acima do script
    return (dir_script.parent / candidato).resolve()


def detectar_formato_csv(caminho, nrows=1000):
    """Tenta descobrir o encoding e separador do CSV"""
    encodings = ["utf-8", "utf-8-sig", "latin1", "cp1252"]
    separators = [";", ",", "\t"]

    melhor = ("utf-8", ";")
    max_cols = 0

    # testa todas as combinações
    for enc in encodings:
        for sep in separators:
            try:
                df = pd.read_csv(caminho, nrows=nrows, sep=sep, encoding=enc, on_bad_lines='skip')
                if len(df.columns) > max_cols:
                    max_cols = len(df.columns)
                    melhor = (enc, sep)
            except:
                continue

    return melhor


def processar_enem_2024(arquivo, chunksize=200_000):
    """Carrega o arquivo do ENEM"""
    
    print(f"\nProcessando ENEM 2024: {arquivo.name}")

    enc, sep = detectar_formato_csv(arquivo)
    print(f"   Detectado: encoding={enc}, separador='{sep}'")

    partes = []
    total = 0
    validos = 0
    sem_escola = 0
    primeiro = True

    try:
        # Processa em chunks pra não estourar memória
        reader = pd.read_csv(
            arquivo,
            chunksize=chunksize,
            sep=sep,
            encoding=enc,
            on_bad_lines='skip',
            usecols=lambda x: x.upper() in [c.upper() for c in COLUNAS_ENEM]
        )

        for i, chunk in enumerate(reader, 1):
            chunk.columns = chunk.columns.str.strip().str.upper().str.replace(r'\s+', '_', regex=True)
            total += len(chunk)

            if primeiro:
                print(f"  Colunas encontradas: {', '.join(chunk.columns[:10])}...")
                primeiro = False

            # Remove registros sem código de escola
            if 'CO_ESCOLA' in chunk.columns:
                antes = len(chunk)
                chunk = chunk[chunk['CO_ESCOLA'].notna()].copy()
                sem_escola += (antes - len(chunk))

            # Filtra registros com pelo menos uma nota válida
            colunas_notas = ['NU_NOTA_CN', 'NU_NOTA_CH', 'NU_NOTA_LC', 'NU_NOTA_MT', 'NU_NOTA_REDACAO']
            condicoes = []
            
            for col in colunas_notas:
                if col in chunk.columns:
                    condicoes.append((chunk[col] > 0) & chunk[col].notna())

            if condicoes:
                # Pelo menos uma nota precisa ser válida
                filtro = condicoes[0]
                for cond in condicoes[1:]:
                    filtro = filtro | cond

                chunk = chunk[filtro].copy()
                validos += len(chunk)

                if not chunk.empty:
                    partes.append(chunk)

            if i % 5 == 0:
                print(f"   {total:,} processados ({validos:,} válidos)...")

    except Exception as e:
        print(f"     Erro: {e}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame()

    if not partes:
        print(f"     Nenhum registro válido!")
        return pd.DataFrame()

    df = pd.concat(partes, ignore_index=True)
    print(f"    {len(df):,} registros carregados")
    if sem_escola > 0:
        print(f"     ({sem_escola:,} sem CO_ESCOLA foram removidos)")

    return df


def processar_censo_escolar(arquivo):
    """Carrega dados do Censo Escolar"""
    
    print(f"\n Processando Censo Escolar: {arquivo.name}")

    enc, sep = detectar_formato_csv(arquivo)
    print(f"   Detectado: encoding={enc}, separador='{sep}'")

    try:
        df = pd.read_csv(
            arquivo,
            sep=sep,
            encoding=enc,
            on_bad_lines='skip',
            usecols=lambda x: x.upper() in [c.upper() for c in COLUNAS_CENSO]
        )

        df.columns = df.columns.str.strip().str.upper().str.replace(r'\s+', '_', regex=True)

        # Remove duplicatas
        if 'CO_ENTIDADE' in df.columns:
            antes = len(df)
            df = df.drop_duplicates(subset=['CO_ENTIDADE'], keep='first')
            if antes != len(df):
                print(f"     {antes - len(df):,} duplicatas removidas")

        print(f"    {len(df):,} escolas carregadas")

        # Mostra distribuição por tipo
        if 'TP_DEPENDENCIA' in df.columns:
            print(f"    Distribuição:")
            deps = {1: 'Federal', 2: 'Estadual', 3: 'Municipal', 4: 'Privada'}
            for cod, nome in deps.items():
                count = (df['TP_DEPENDENCIA'] == cod).sum()
                if count > 0:
                    print(f"      {nome}: {count:,}")

        return df

    except Exception as e:
        print(f"     Erro: {e}")
        return pd.DataFrame()


def consolidar_dados(arquivo_enem, arquivo_censo, caminho_saida, chunksize=200_000):
    """Junta os dados do ENEM com o Censo"""
    
    print("\n" + "="*70)
    print("CONSOLIDAÇÃO ENEM 2024 + CENSO ESCOLAR")
    print("="*70)

    # Carrega ENEM
    df_enem = processar_enem_2024(arquivo_enem, chunksize=chunksize)

    if df_enem.empty:
        print("\n Nenhum dado do ENEM válido!")
        return

    # Carrega Censo
    df_censo = processar_censo_escolar(arquivo_censo)

    if df_censo.empty:
        print("\n  Censo não carregou. Salvando só o ENEM...")
        df_final = df_enem
    else:
        print(f"\n Fazendo merge...")
        
        # Renomeia pra bater as chaves
        df_censo = df_censo.rename(columns={'CO_ENTIDADE': 'CO_ESCOLA'})
        
        # Adiciona sufixo nas outras colunas do censo
        censo_cols = {c: f'{c}_CENSO' for c in df_censo.columns if c != 'CO_ESCOLA'}
        df_censo = df_censo.rename(columns=censo_cols)

        df_final = df_enem.merge(df_censo, on='CO_ESCOLA', how='left')

        com_censo = df_final['NO_ENTIDADE_CENSO'].notna().sum()
        sem_censo = df_final['NO_ENTIDADE_CENSO'].isna().sum()

        print(f"    Resultado:")
        print(f"      • {com_censo:,} com dados do Censo ({com_censo/len(df_final)*100:.1f}%)")
        print(f"      • {sem_censo:,} sem dados do Censo ({sem_censo/len(df_final)*100:.1f}%)")

    # Salva arquivo final
    print(f"\nSalvando...")
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    df_final.to_csv(caminho_saida, index=False, encoding='utf-8', sep=';')

    print(f"    {caminho_saida}")
    print(f"    {len(df_final):,} registros x {len(df_final.columns)} colunas")

    print("\n" + "="*70)
    print(" PRONTO!")
    print("="*70)


def main():
    parser = argparse.ArgumentParser(description="Consolida ENEM com Censo Escolar")
    parser.add_argument("-i", "--input", required=True, help="Diretório com os CSVs")
    parser.add_argument("-o", "--output", required=True, help="Arquivo de saída")
    parser.add_argument("--enem", default=None)
    parser.add_argument("--censo", default=None)
    parser.add_argument("--chunksize", type=int, default=200_000)
    args = parser.parse_args()
    
    script_dir = Path(__file__).parent.resolve()
    input_dir = resolver_caminho(args.input, script_dir)
    output_path = resolver_caminho(args.output, script_dir)
    
    if not input_dir.exists() or not input_dir.is_dir():
        raise FileNotFoundError(f"Diretório não encontrado: {input_dir}")
    
    # Acha arquivo do ENEM
    if args.enem:
        enem_file = resolver_caminho(args.enem, script_dir)
    else:
        candidates = list(input_dir.glob("RESULTADOS_2024.csv")) + \
                    list(input_dir.glob("resultados_2024.csv"))
        if not candidates:
            raise FileNotFoundError(f"RESULTADOS_2024.csv não encontrado em {input_dir}")
        enem_file = candidates[0]
    
    if not enem_file.exists():
        raise FileNotFoundError(f"Arquivo ENEM não encontrado: {enem_file}")
    
    # Acha arquivo do Censo
    if args.censo:
        censo_file = resolver_caminho(args.censo, script_dir)
    else:
        candidates = list(input_dir.glob("*ed_basica*2024*.csv")) + \
                    list(input_dir.glob("*censo*2024*.csv")) + \
                    list(input_dir.glob("microdados_ed_basica_2024.csv"))
        if not candidates:
            raise FileNotFoundError(
                f"Arquivo do Censo não encontrado em {input_dir}\n"
                f"Procurei por: *ed_basica*2024*.csv, *censo*2024*.csv"
            )
        censo_file = candidates[0]
    
    if not censo_file.exists():
        raise FileNotFoundError(f"Arquivo Censo não encontrado: {censo_file}")
    
    consolidar_dados(enem_file, censo_file, output_path, chunksize=args.chunksize)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n Erro: {e}", file=sys.stderr)
        sys.exit(1)