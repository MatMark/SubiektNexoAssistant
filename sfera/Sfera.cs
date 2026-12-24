using System.IO;
using InsERT.Moria.Asortymenty;
using InsERT.Moria.Sfera;
using InsERT.Mox.Product;

namespace SferaAdapter;

internal static class Sfera
{
    internal static string RenameProduct(Rename job, string login, string password)
    {
        var connection = DanePolaczenia.Jawne(
            job.Server, job.Database, autentykacjaWindowsDoSerwera: true,
            katalogBinariow: Path.Combine(Program.Required("NEXO_SDK"), "Bin"));
        var manager = new MenedzerPolaczen();
        using var session = manager.Polacz(connection, ProductId.Subiekt);
        if (!session.ZalogujOperatora(login, password))
            return "rejected";

        var products = session.PodajObiektTypu<IAsortymenty>();
        var row = products.Dane.Wszystkie().SingleOrDefault(p => p.Id == job.ProductId);
        if (row is null) return "conflict";
        using var product = products.Znajdz(row);
        if (product is null || product.Dane.Id != job.ProductId || product.Dane.Symbol != job.Symbol ||
            product.Dane.Nazwa != job.OldName || product.Dane.IsInRecycleBin ||
            Convert.ToHexString(product.Dane.TimeStamp) != job.Version)
            return "conflict";

        product.Dane.Nazwa = job.NewName;
        if (job.Expires <= DateTimeOffset.UtcNow.ToUnixTimeSeconds()) return "rejected";
        return product.Zapisz() ? "saved" : "rejected";
    }
}
