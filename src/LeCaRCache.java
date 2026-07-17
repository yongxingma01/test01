import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.*;

public class LeCaRCache {
    private Map<String, Integer> cache; // 存储缓存的内容和它们的访问次数
    private int cacheSize; // 缓存的大小
    private int totalRequests; // 总请求数
    private int cacheHits; // 缓存命中次数

    public LeCaRCache(int cacheSize) {
        this.cacheSize = cacheSize;
        this.cache = new HashMap<>();
        this.totalRequests = 0;
        this.cacheHits = 0;
    }

    // 处理每个请求
    public boolean access(String request) {
        totalRequests++;

        if (cache.containsKey(request)) {
            // 如果缓存命中，增加访问次数
            cache.put(request, cache.get(request) + 1);
            cacheHits++; // 增加命中计数
            return true;
        } else {
            // 如果缓存未命中，插入新的请求
            if (cache.size() >= cacheSize) {
                // 缓存满了，执行LeCaR逐出操作
                evict();
            }
            // 插入请求
            cache.put(request, 1);
            return false;
        }
    }

    // 逐出最少访问的内容
    private void evict() {
        // 找到访问次数最少的条目
        String leastAccessed = null;
        int minAccessCount = Integer.MAX_VALUE;

        // 遍历缓存，找到访问次数最少的条目
        for (Map.Entry<String, Integer> entry : cache.entrySet()) {
            if (entry.getValue() < minAccessCount) {
                minAccessCount = entry.getValue();
                leastAccessed = entry.getKey();
            }
        }
        // 删除最少访问的条目
        cache.remove(leastAccessed);
    }

    // 计算命中率，并将其转换为百分数
    public double calculateHitRate() {
        if (totalRequests == 0) {
            return 0.0;
        }
        // 计算命中率并返回百分数
        return (double) cacheHits / totalRequests * 100;
    }

    public static void main(String[] args) {
        String fileName = "src//trace.txt"; // 假设CSV文件名 trace.txt  1110.csv  twitter_cluster52.csv
        int cacheSize = 200; // 假设缓存大小
        LeCaRCache cache = new LeCaRCache(cacheSize);

        long startTime = System.nanoTime(); // 记录程序开始时间

        try (BufferedReader reader = new BufferedReader(new FileReader(fileName))) {
            String line;
            while ((line = reader.readLine()) != null) {
                String[] requests = line.split(","); // 假设每行是以逗号分隔的请求
                for (String request : requests) {
                    cache.access(request);
                }
            }
        } catch (IOException e) {
            e.printStackTrace();
        }

        long endTime = System.nanoTime(); // 记录程序结束时间
        long duration = (endTime - startTime) / 1000000; // 计算程序运行时间，单位为毫秒

        // 计算命中率，并保留两位小数
        double hitRate = cache.calculateHitRate();
        System.out.printf("Cache Hit Rate: %.2f%%\n", hitRate); // 输出百分数格式的命中率
        System.out.println("Program Runtime: " + duration + " ms");
    }
}
