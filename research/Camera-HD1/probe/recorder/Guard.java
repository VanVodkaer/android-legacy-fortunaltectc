// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashSet;
import java.util.Properties;
import java.util.Set;
import java.util.function.Function;

import static org.ctclab.hdsurface.Metrics.require;

/** Signed regression-test manifest. Neither intents nor shared storage supply these checks. */
final class Guard {
    interface Reader { InputStream open(String name) throws IOException; }

    private final Properties rules = new Properties();
    private boolean checked;

    Guard(InputStream asset) throws IOException {
        rules.load(asset);
        require(rules.size() == 8, "test_manifest");
        Set<String> paths = new HashSet<>(), params = new HashSet<>();
        for (int i = 0; i < 2; ++i) {
            String path = read("file.", i, "/vendor/lib(64)?/(hw/)?[A-Za-z0-9_.@+-]+[.]so");
            String key = read("param.", i, "[A-Za-z0-9_.-]+");
            read("digest.", i, "[0-9a-f]{64}");
            read("value.", i, "[A-Za-z0-9_.-]+");
            require(paths.add(path) && params.add(key), "duplicate_rule");
        }
    }

    private String read(String field, int index, String pattern) {
        String value = rules.getProperty(field + index);
        require(value != null && value.matches(pattern), "invalid_rule");
        return value;
    }

    void checkFiles(Reader files) throws IOException, NoSuchAlgorithmException {
        checked = false;
        byte[] bytes = new byte[8192];
        for (int i = 0; i < 2; ++i) {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            int count = 0;
            try (InputStream file = files.open(rules.getProperty("file." + i))) {
                for (int n; (n = file.read(bytes)) != -1;) {
                    count += n;
                    require(n > 0 && count <= 1048576, "library_size");
                    md.update(bytes, 0, n);
                }
            }
            StringBuilder hex = new StringBuilder();
            for (byte b : md.digest()) hex.append(Integer.toHexString((b & 255) + 256).substring(1));
            require(count > 0 && rules.getProperty("digest." + i).contentEquals(hex), "wrong_camera_build");
        }
        checked = true;
    }

    void checkLive(Function<String, String> lookup) {
        require(checked, "unchecked_pair");
        for (int i = 0; i < 2; ++i)
            require(rules.getProperty("value." + i).equals(lookup.apply(rules.getProperty("param." + i))),
                "inactive_bridge");
    }
}
