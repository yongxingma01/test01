import java.util.*;

class S3FIFO {
    private final int S_CAPACITY;  // S缓存的容量 (10%)
    private final int M_CAPACITY;  // M缓存的容量 (90%)
    private final int G_CAPACITY;  // G缓存的容量 (与M相同)

    private final LinkedHashMap<String, CacheEntry> S;  // S缓存队列
    private final LinkedHashMap<String,CacheEntry> M;  // M缓存队列
    private final Set<String> G;  // G缓存集合，用HashSet存储


    private int hits = 0;  // 命中次数
    private int misses = 0;  // 未命中次数

    public S3FIFO(int totalSize) {
        this.S_CAPACITY = totalSize / 10;
        this.M_CAPACITY = totalSize - S_CAPACITY;
        this.G_CAPACITY = M_CAPACITY;

        this.S = new LinkedHashMap<>(); //按照插入顺序
        this.M = new LinkedHashMap<>(0,0.75f,true);//按照访问顺序
        this.G = new HashSet<>();
        //this.allEntries = new HashMap<>();
    }

    // 读数据，更新缓存
    public void read(String data) {
        CacheEntry entry = null;
        if (S.containsKey(data)){ // 如果数据已经在M或S缓存中，表示命中，增加频率并更新缓存
            hits++;
            entry = S.get(data);
            int freq = entry.freq;
            entry.freq = Math.min(freq+1,3);
            S.put(data,entry);
        } else if (M.containsKey(data)) {
            hits++;
            entry = M.get(data);
            int freq = entry.freq;
            entry.freq = Math.min(freq+1,3);
            M.put(data,entry);
        }else{
            misses++;//未命中就插入新的
            entry = new CacheEntry(data);
            //allEntries.put(data, entry);
            insert(entry);
        }
    }

    // 插入缓存
    private void insert(CacheEntry entry) {
        if (S.size() >= S_CAPACITY || M.size() >= M_CAPACITY) {
            evict();
        }

        if (G.contains(entry.id)) {
            M.put(entry.id, entry);  // 如果数据在G中，插入M缓存头部
            G.remove(entry.id);
            return ;
        } else {

            S.put(entry.id, entry);  // 否则插入S缓存头部
        }

    }

    // 逐出操作
    private void evict() {
        if (S.size() >= S_CAPACITY) {
            evictS();
        } else {
            evictM();
        }
    }

    // 逐出S缓存
    private void evictS() {
        boolean evicted = false;
        while (!evicted && !S.isEmpty()) {//未逐出以及非空
            //CacheEntry entry = S.pollLast();
            CacheEntry entry = null;
//            for (Map.Entry<String,CacheEntry> en: S.entrySet()) {
//               entry  = en.getValue();
//                break;
//            }
//            Iterator<Map.Entry<String, CacheEntry>> iterator = S.entrySet().iterator(); //在s中删除
//            iterator.remove();

            Iterator<Map.Entry<String, CacheEntry>> iterator = S.entrySet().iterator();
            if (iterator.hasNext()) {
                Map.Entry<String, CacheEntry> eldestEntry = iterator.next();
                entry = eldestEntry.getValue(); // 获取并保存被删除元素的值
                iterator.remove(); // 安全地移除第一个元素
            }
            if (entry.freq >= 1) {
                entry.freq = 0;
                if (M.size() >= M_CAPACITY) {
                    evictM();  // M满了，需要逐出
                }
                M.put(entry.id,entry);  // 频率大于等于1的放入M

            }else{
                G.add(entry.id);  // 频率为1的放入G
            }
            evicted = true;
        }
    }

    // 逐出M缓存
    private void evictM() {
        boolean evicted = false;
        while (!evicted && !M.isEmpty()) {
           // CacheEntry entry = M.pollLast();
            CacheEntry entry = null;
            for (Map.Entry<String,CacheEntry> en: M.entrySet()) {
                entry  = en.getValue();
                break;
            }
//            Iterator<Map.Entry<String, CacheEntry>> iterator = M.entrySet().iterator();
//            if (iterator.hasNext()) {
//                Map.Entry<String, CacheEntry> eldestEntry = iterator.next();
//                entry = eldestEntry.getValue(); // 获取并保存被删除元素的值
//                iterator.remove(); // 安全地移除第一个元素
//            }
            if (entry.freq > 0) {
                entry.freq--;
                M.put(entry.id,entry);  // 如果频率大于0，继续保持在M

            } else {
                evicted = true;
                M.remove(entry.id);
                // 将频率为0的元素移除
            }
        }
    }

    // 计算命中率
    public double getHitRate() {
        return (double) hits / (hits +misses);
    }

    // 计算程序运行时间
    public void runAndPrintStats(List<String> requests) {
        long startTime = System.nanoTime();

        for (String request : requests) {
            read(request);
        }

        long endTime = System.nanoTime();
        double hitRate = getHitRate();
        long duration = (endTime - startTime)/1000000; //转换为毫秒

        System.out.println("Hit Rate: " + hitRate + "  hits:" +hits +"  misses:"+ misses);
        System.out.println("Total Requests: " + (hits + misses));
        System.out.println("Execution Time (毫秒): " + duration);
    }
}
