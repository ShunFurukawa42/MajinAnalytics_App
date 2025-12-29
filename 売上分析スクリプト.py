"""
売上データ分析スクリプト
参照ファイル: misaki.md, yamamo.md, karen.md, 売上分析の心得.md
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import openpyxl
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.chart import BarChart, LineChart, Reference
import os
import glob
# chardetがインストールされていない場合の代替
try:
    import chardet
except ImportError:
    chardet = None
    print("⚠ chardetがインストールされていません。pip install chardet でインストールすると文字コード検出がより正確になります。")

# ファイル読み込み
def load_data():
    """CSVファイルを読み込む（スクリプトと同じディレクトリ）"""
    # スクリプトファイルのディレクトリを取得
    script_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"スクリプトのディレクトリ: {script_dir}")
    
    # スクリプトと同じディレクトリでCSVファイルを検索
    csv_files = glob.glob(os.path.join(script_dir, "order_analysis*.csv"))
    
    # 見つからない場合は、os.listdirで直接検索
    if not csv_files:
        all_files = os.listdir(script_dir)
        csv_files = [os.path.join(script_dir, f) for f in all_files 
                     if 'order_analysis' in f.lower() and f.endswith('.csv')]
        print(f"os.listdirで検索: {len(csv_files)}個のCSVファイルが見つかりました")
    
    if not csv_files:
        # デバッグ情報
        all_files = os.listdir(script_dir)
        csv_all = [f for f in all_files if f.endswith('.csv')]
        print(f"ディレクトリ内の全CSVファイル: {csv_all}")
        raise FileNotFoundError(f"CSVファイルが見つかりません。ディレクトリ: {script_dir}")
    
    # 日付順（新しい順）にソート
    csv_files.sort(key=os.path.getmtime, reverse=True)
    print(f"見つかったCSVファイル数: {len(csv_files)}")
    
    import csv
    
    # 各ファイルをチェックして、正しいデータ構造（注文日時などの列がある）ものを見つける
    for file_path in csv_files:
        print(f"チェック中: {os.path.basename(file_path)}")
        
        # まず、encodingを検出
        detected_encoding = None
        if chardet:
            try:
                with open(file_path, 'rb') as f:
                    raw_data = f.read(10000)
                result = chardet.detect(raw_data)
                detected_encoding = result['encoding']
            except:
                pass
        
        # 試行するエンコーディング
        encodings_to_try = ['shift_jis', 'cp932', 'utf-8-sig', 'utf-8', 'euc-jp']
        if detected_encoding and detected_encoding.lower() not in ['ascii', 'utf-8']:
            encodings_to_try.insert(0, detected_encoding)
            
        df = None
        
        for enc in encodings_to_try:
            try:
                with open(file_path, 'r', encoding=enc, newline='', errors='replace') as f:
                    reader = csv.reader(f)
                    rows = list(reader)
                    
                    if not rows:
                        continue
                    
                    # ヘッダー行を探す（列数が最も多い行）
                    header_index = -1
                    max_cols = 0
                    
                    for i, row in enumerate(rows[:20]):
                        if len(row) > max_cols:
                            max_cols = len(row)
                            header_index = i
                    
                    if max_cols < 5:
                        continue
                        
                    headers = rows[header_index]
                    
                    # 必須列が含まれているかチェック
                    # shift_jisで読み込んだ文字列内に '日時' や 'Date' が含まれているか
                    header_str = ",".join([str(h) for h in headers])
                    if '日時' not in header_str and '日' not in header_str and 'Date' not in header_str:
                        # 日付列がない場合はスキップ（サマリデータの可能性が高い）
                        # ただし、最初のファイルでエンコーディングが間違っているだけの可能性もあるので
                        # ここで即決は危険だが、shift_jis/utf-8など主要なものを試した後ならOK
                        continue
                    
                    # データフレーム作成
                    data = rows[header_index+1:]
                    
                    # 列名の重複を防ぐ
                    used_headers = set()
                    clean_headers = []
                    for h in headers:
                        h_str = str(h).strip()
                        if h_str in used_headers or not h_str:
                            i = 1
                            while f"{h_str}_{i}" in used_headers:
                                i += 1
                            h_str = f"{h_str}_{i}"
                        clean_headers.append(h_str)
                        used_headers.add(h_str)
                    
                    df = pd.DataFrame(data, columns=clean_headers)
                    print(f"[OK] {enc} で読み込み成功 (ファイル: {os.path.basename(file_path)}, ヘッダー: {header_index}行目)")
                    break
            except Exception:
                continue
        
        if df is not None:
            # 必要な列があるか最終確認
            date_col_exists = any('日' in str(h) or 'date' in str(h).lower() for h in df.columns)
            if date_col_exists:
                print(f"[OK] 有効なデータファイルとして採用: {os.path.basename(file_path)}")
                return df, file_path
            else:
                print(f"[SKIP] 日付列が見つからないためスキップ: {os.path.basename(file_path)}")
    
    raise ValueError("分析可能なCSVファイルが見つかりませんでした。（'注文日時'などの列を持つファイルが必要です）")

# データ前処理
def preprocess_data(df):
    """データの前処理"""
    # 日付列の処理（列名を確認して適切に処理）
    print(f"[debug] 全列名: {list(df.columns)}")
    date_columns = [col for col in df.columns if '日' in str(col) or 'date' in str(col).lower()]
    print(f"[debug] 検出された日付列: {date_columns}")
    
    # 数値列の処理
    numeric_columns = [col for col in df.columns if any(x in str(col) for x in ['金額', '数量', '単価', 'price', 'amount', 'quantity'])]
    
    # 日付列をdatetime型に変換
    for col in date_columns:
        try:
            df[col] = pd.to_datetime(df[col], errors='coerce')
        except:
            pass
    
    # 数値列を数値型に変換
    for col in numeric_columns:
        try:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        except:
            pass
    
    # 週、週末/平日の追加
    if date_columns:
        date_col = date_columns[0]
        df['週'] = df[date_col].dt.isocalendar().week
        df['年'] = df[date_col].dt.year
        df['月'] = df[date_col].dt.month
        df['日'] = df[date_col].dt.day
        df['曜日'] = df[date_col].dt.day_name()
        df['週末/平日'] = df[date_col].dt.dayofweek.apply(lambda x: '週末' if x >= 5 else '平日')
    
    return df

# misaki.mdの要件: TSを日別で出力、昨年との比較
def create_ts_daily_analysis(df, writer):
    """タイムセールの日別分析（misaki.md要件）"""
    # 日別集計
    daily_summary = df.groupby('日').agg({
        '金額': ['sum', 'mean', 'count'],
        '数量': 'sum'
    }).reset_index()
    
    daily_summary.columns = ['日', '売上合計', '平均単価', '取引件数', '数量合計']
    
    # オフ率の計算（元の価格とセール価格の比較）
    # 注: 実際の列名に合わせて調整が必要
    
    daily_summary.to_excel(writer, sheet_name='TS日別分析', index=False)
    print("x TS日別分析シートを作成しました")

# yamamo.mdの要件: 品番別、マーケットプレイス別
def create_product_marketplace_analysis(df, writer):
    """品番別・マーケットプレイス別分析（yamamo.md要件）"""
    # 品番列とマーケットプレイス列を探す
    product_col = [col for col in df.columns if '品番' in str(col)][0] if [col for col in df.columns if '品番' in str(col)] else None
    mp_col = [col for col in df.columns if 'マーケット' in str(col) or 'marketplace' in str(col).lower()][0] if [col for col in df.columns if 'マーケット' in str(col) or 'marketplace' in str(col).lower()] else None
    
    if product_col and mp_col:
        pivot = pd.pivot_table(
            df,
            values='金額',
            index=product_col,
            columns=mp_col,
            aggfunc=['sum', 'count', 'mean'],
            fill_value=0
        )
        pivot.to_excel(writer, sheet_name='品番×MP分析')
        print("[OK] 品番×MP分析シートを作成しました")

# karen.mdの要件: 月間・週間分析
def create_monthly_weekly_analysis(df, writer):
    """月間・週間分析（karen.md要件）"""
    # 月間分析
    monthly = df.groupby(['年', '月']).agg({
        '金額': ['sum', 'mean', 'count'],
        '数量': 'sum'
    }).reset_index()
    monthly.columns = ['年', '月', '売上合計', '平均単価', '取引件数', '数量合計']
    monthly.to_excel(writer, sheet_name='月間分析', index=False)
    
    # 週間分析
    weekly = df.groupby(['年', '週']).agg({
        '金額': ['sum', 'mean', 'count'],
        '数量': 'sum'
    }).reset_index()
    weekly.columns = ['年', '週', '売上合計', '平均単価', '取引件数', '数量合計']
    weekly.to_excel(writer, sheet_name='週間分析', index=False)
    
    print("[OK] 月間・週間分析シートを作成しました")

# karen.mdの要件: MP別、クーポン経由、ショップ別
def create_mp_coupon_shop_analysis(df, writer):
    """MP別・クーポン経由・ショップ別分析（karen.md要件）"""
    # MP別分析
    mp_col = [col for col in df.columns if 'マーケット' in str(col) or 'marketplace' in str(col).lower()]
    if mp_col:
        mp_analysis = df.groupby(mp_col[0]).agg({
            '金額': ['sum', 'mean', 'count'],
            '数量': 'sum'
        }).reset_index()
        mp_analysis.columns = [mp_col[0], '売上合計', '平均単価', '取引件数', '数量合計']
        mp_analysis.to_excel(writer, sheet_name='MP別分析', index=False)
    
    # クーポン経由分析
    coupon_col = [col for col in df.columns if 'クーポン' in str(col) or 'coupon' in str(col).lower()]
    if coupon_col:
        coupon_analysis = df.groupby(coupon_col[0]).agg({
            '金額': ['sum', 'mean', 'count'],
            '数量': 'sum'
        }).reset_index()
        coupon_analysis.columns = [coupon_col[0], '売上合計', '平均単価', '取引件数', '数量合計']
        coupon_analysis.to_excel(writer, sheet_name='クーポン経由分析', index=False)
    
    print("[OK] MP別・クーポン経由分析シートを作成しました")

# 売上分析の心得.mdの要件: PV×CVR×客単価
def create_funnel_analysis(df, writer):
    """ファネル分析（売上分析の心得.md要件）"""
    # 売上 = PV × CVR × 客単価
    # 注: PV、CVRのデータがCSVに含まれていない場合は、別途データソースが必要
    
    summary = pd.DataFrame({
        '指標': ['売上合計', '平均単価', '取引件数', '数量合計'],
        '値': [
            df['金額'].sum() if '金額' in df.columns else 0,
            df['金額'].mean() if '金額' in df.columns else 0,
            len(df),
            df['数量'].sum() if '数量' in df.columns else 0
        ]
    })
    
    summary.to_excel(writer, sheet_name='ファネル分析', index=False)
    print("[OK] ファネル分析シートを作成しました")

# メイン処理
def main():
    """メイン処理"""
    try:
        # スクリプトファイルのディレクトリを取得
        script_dir = os.path.dirname(os.path.abspath(__file__))
        print(f"スクリプトのディレクトリ: {script_dir}")
        
        # データ読み込み
        df, source_file = load_data()
        print(f"\nデータ読み込み完了: {len(df)}行")
        print(f"列名: {list(df.columns)[:10]}...")  # 最初の10列を表示
        
        # データ前処理
        df = preprocess_data(df)
        
        # Excelファイル作成（スクリプトと同じディレクトリに出力）
        output_file = os.path.join(script_dir, f"売上分析_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
        writer = pd.ExcelWriter(output_file, engine='openpyxl')
        
        # 各分析シートを作成
        print("\n分析シートを作成中...")
        
        # 1. TS日別分析（misaki.md）
        try:
            create_ts_daily_analysis(df, writer)
        except Exception as e:
            print(f"[WARN] TS日別分析でエラー: {e}")
        
        # 2. 品番×MP分析（yamamo.md）
        try:
            create_product_marketplace_analysis(df, writer)
        except Exception as e:
            print(f"[WARN] 品番×MP分析でエラー: {e}")
        
        # 3. 月間・週間分析（karen.md）
        try:
            create_monthly_weekly_analysis(df, writer)
        except Exception as e:
            print(f"[WARN] 月間・週間分析でエラー: {e}")
        
        # 4. MP別・クーポン経由分析（karen.md）
        try:
            create_mp_coupon_shop_analysis(df, writer)
        except Exception as e:
            print(f"[WARN] MP別・クーポン経由分析でエラー: {e}")
        
        # 5. ファネル分析（売上分析の心得.md）
        try:
            create_funnel_analysis(df, writer)
        except Exception as e:
            print(f"[WARN] ファネル分析でエラー: {e}")
        
        # 元データも保存
        df.to_excel(writer, sheet_name='元データ', index=False)
        
        writer.close()
        
        print(f"\n[OK] 分析完了！")
        print(f"出力ファイル: {output_file}")
        
    except Exception as e:
        print(f"エラーが発生しました: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()










