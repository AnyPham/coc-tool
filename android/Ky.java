import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.util.Base64;

/** java Ky.java <tệp>: ký tệp bằng khóa đã ký app, in chữ ký ra. App chỉ nhận bản vá có chữ ký này. */
class Ky {
    public static void main(String[] a) throws Exception {
        var box = KeyStore.getInstance(new File(System.getProperty("user.home"), ".android/debug.keystore"), "android".toCharArray());
        var sign = Signature.getInstance("SHA256withRSA");
        sign.initSign((PrivateKey) box.getKey("androiddebugkey", "android".toCharArray()));
        sign.update(Files.readAllBytes(Path.of(a[0])));
        System.out.print(Base64.getEncoder().encodeToString(sign.sign()));
    }
}
