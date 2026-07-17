import java.io.*;
import java.util.*;

public class FIFOCache {
    private int cacheSize; // 缓存大小
    private Queue<String> cache; // FIFO缓存队列
    private Set<String> cacheSet; // 用于快速检查是否在缓存中
    private int hitCount; // 命中计数
    private int totalRequests; // 总请求计数

    public FIFOCache(int cacheSize) {
        this.cacheSize = cacheSize;
        this.cache = new LinkedList<>();
        this.cacheSet = new HashSet<>();
        this.hitCount = 0;
        this.totalRequests = 0;
    }

    // 模拟访问缓存
    public void accessCache(String request) {
        totalRequests++;

        // 检查请求是否命中缓存
        if (cacheSet.contains(request)) {
            hitCount++;
        } else {
            // 如果缓存已满，移除最老的元素
            if (cache.size() >= cacheSize) {
                String evicted = cache.poll();
                cacheSet.remove(evicted);
            }
            // 插入新的请求到缓存中
            cache.offer(request);
            cacheSet.add(request);
        }
    }

    // 计算命中率
    public double getHitRate() {
        return (double) hitCount / totalRequests;
    }

    public static void main(String[] args) {
        // 设置缓存大小
        int cacheSize = 100;

        // 创建FIFO缓存实例
        FIFOCache fifoCache = new FIFOCache(cacheSize);

        // 读取文件并处理
        long startTime = System.currentTimeMillis();
        try (BufferedReader reader = new BufferedReader(new FileReader("src//twitter_cluster52.csv"))) {// trace.txt  1110.csv  twitter_cluster52.csv
            String line;
            while ((line = reader.readLine()) != null) {
                String request = line.trim(); // 读取字符请求
                fifoCache.accessCache(request);
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        long endTime = System.currentTimeMillis();

        // 输出结果
        System.out.println("Cache Hit Rate: " + fifoCache.getHitRate());
        System.out.println("Total Requests: " + fifoCache.totalRequests);
        System.out.println("Cache Hits: " + fifoCache.hitCount);
        System.out.println("Program Execution Time: " + (endTime - startTime) + " ms");
    }
}
