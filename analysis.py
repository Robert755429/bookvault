import pandas as pd
df = pd.read_csv("data/books.csv")
print(f"LIBRI: {len(df)} | PREZZO MEDIO: {df['Price'].mean():.2f}€ | RATING MEDIO: {df['User Rating'].mean():.2f}")
print(df.groupby("Genre").agg(Libri=("Name","count"), Prezzo=("Price","mean"), Rating=("User Rating","mean")).round(2))
print(df.sort_values("Reviews", ascending=False)[["Name","Author","Reviews","User Rating","Price"]].head(10).to_string(index=False))
print(df["Author"].value_counts().head(10))
