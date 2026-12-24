using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace SferaAdapter;

internal record Target(string Server, string Database);
internal record Rename(Guid Id, string Server, string Database, int ProductId, string Symbol,
                       string OldName, string NewName, string Version, long Expires);

internal static class Program
{
    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow
    };

    internal static string Required(string key) =>
        Environment.GetEnvironmentVariable(key) is { Length: > 0 } value
            ? value : throw new InvalidOperationException(key);

    [STAThread]
    public static int Main(string[] args)
    {
        if (args is ["--check"])
            return Check();
        if (args is not ["--run"] || Environment.GetEnvironmentVariable("SFERA_WRITES") != "1")
        {
            Console.Error.WriteLine("Zapis wyłączony. Dostępny test lokalny --check.");
            return 2;
        }

        try
        {
            var target = new Target(Required("SFERA_SERVER"), Required("SFERA_DATABASE"));
            var token = Required("SFERA_TOKEN");
            if (token.Length < 32 || !File.Exists(Path.Combine(Required("NEXO_SDK"), "Bin", "InsERT.Moria.Sfera.dll")))
                throw new InvalidOperationException();
            var login = Required("SFERA_OPERATOR");
            var password = Required("SFERA_PASSWORD");
            using var client = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
            {
                BaseAddress = new Uri("http://127.0.0.1:18080/api/sfera/"),
                Timeout = TimeSpan.FromSeconds(15)
            };
            client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
            Console.WriteLine($"Oczekiwanie na zatwierdzone operacje dla {target.Server} / {target.Database}.");
            while (true)
            {
                using var response = client.PostAsJsonAsync("claim", target, Json).GetAwaiter().GetResult();
                response.EnsureSuccessStatusCode();
                var job = response.Content.ReadFromJsonAsync<Rename>(Json).GetAwaiter().GetResult();
                if (job is null)
                {
                    Thread.Sleep(2500);
                    continue;
                }

                Console.WriteLine($"Pobrano operację {job.Id}.");
                string result;
                try
                {
                    result = Execute(job, target, () => Sfera.RenameProduct(job, login, password));
                }
                catch (Exception)
                {
                    // Wyjątek po Zapisz() nie wyklucza zapisu. Nie powtarzamy operacji.
                    result = "unknown";
                }
                Console.WriteLine($"{job.Id} — {result}");
                using var receipt = client.PostAsJsonAsync($"{job.Id}/result", new {status = result}, Json)
                    .GetAwaiter().GetResult();
                receipt.EnsureSuccessStatusCode();
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Adapter zatrzymany ({ex.GetType().Name}). Sprawdź konfigurację i stan ostatniej operacji.");
            return 1;
        }
    }

    private static string Execute(Rename job, Target target, Func<string> save)
    {
        if (job.Id == Guid.Empty || job.Server != target.Server || job.Database != target.Database ||
            job.ProductId <= 0 || string.IsNullOrWhiteSpace(job.Symbol) ||
            string.IsNullOrWhiteSpace(job.OldName) || string.IsNullOrWhiteSpace(job.NewName) ||
            job.NewName.Length > 255 || job.NewName != job.NewName.Trim() ||
            job.NewName.Any(char.IsControl) || job.NewName == job.OldName ||
            job.Version.Length != 16 || !job.Version.All(Uri.IsHexDigit) ||
            job.Expires <= DateTimeOffset.UtcNow.ToUnixTimeSeconds())
            return "rejected";
        return save();
    }

    private static int Check()
    {
        // JIT weryfikuje powiązanie metody z SDK, bez jej wywoływania.
        Func<Rename, string, string, string> operation = Sfera.RenameProduct;
        RuntimeHelpers.PrepareMethod(operation.Method.MethodHandle);
        Console.WriteLine(typeof(InsERT.Moria.Sfera.MenedzerPolaczen).Assembly.FullName);
        var target = new Target("example", "Nexo_Demo");
        var job = new Rename(Guid.NewGuid(), target.Server, target.Database, 1, "ABC", "Stara", "Nowa",
                             "0000000000000001", DateTimeOffset.UtcNow.ToUnixTimeSeconds() + 60);
        var calls = 0;
        string Fake() { calls++; return "saved"; }
        foreach (var invalid in new[] { job with { Database = "inna" }, job with { Server = "inny" },
                 job with { NewName = " " }, job with { NewName = job.OldName }, job with { Expires = 0 },
                 job with { ProductId = 0 }, job with { Version = "bad" } })
            if (Execute(invalid, target, Fake) != "rejected") return 1;
        var wire = JsonSerializer.Serialize(job, Json);
        if (JsonSerializer.Deserialize<Rename>(wire, Json) != job ||
            Execute(job, target, Fake) != "saved" || calls != 1) return 1;
        Console.WriteLine("OK. Test walidacji bez logowania do nexo i bez zapisu.");
        return 0;
    }
}
