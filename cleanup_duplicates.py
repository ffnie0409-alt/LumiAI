import os
import hashlib

def get_file_hash(filepath):
    hasher = hashlib.md5()
    with open(filepath, 'rb') as f:
        buf = f.read(65536)
        while len(buf) > 0:
            hasher.update(buf)
            buf = f.read(65536)
    return hasher.hexdigest()

def cleanup_duplicates(directory):
    print(f"正在检查目录: {directory}")
    if not os.path.exists(directory):
        print("目录不存在")
        return
    
    seen_hashes = {}
    files_to_keep = []
    files_to_delete = []
    
    for filename in sorted(os.listdir(directory)):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif')):
            filepath = os.path.join(directory, filename)
            try:
                file_hash = get_file_hash(filepath)
                if file_hash not in seen_hashes:
                    seen_hashes[file_hash] = filepath
                    files_to_keep.append(filename)
                else:
                    print(f"发现重复: {filename} 与 {os.path.basename(seen_hashes[file_hash])} 相同")
                    files_to_delete.append(filepath)
            except Exception as e:
                print(f"处理文件 {filename} 时出错: {e}")
    
    print(f"\n保留 {len(files_to_keep)} 个文件")
    print(f"准备删除 {len(files_to_delete)} 个重复文件")
    
    if files_to_delete:
        print("\n删除的文件:")
        for filepath in files_to_delete:
            print(f"  - {os.path.basename(filepath)}")
            os.remove(filepath)
        print(f"\n成功删除了 {len(files_to_delete)} 个重复文件！")
    else:
        print("没有发现重复文件")

if __name__ == "__main__":
    base_dir = "/Users/cengxinghao/Documents/trae_projects/user_data/3"
    print("=" * 50)
    print("清理款式图重复文件")
    print("=" * 50)
    cleanup_duplicates(os.path.join(base_dir, "style_images"))
    
    print("\n" + "=" * 50)
    print("清理印花图重复文件")
    print("=" * 50)
    cleanup_duplicates(os.path.join(base_dir, "fabric_images"))
    
    print("\n" + "=" * 50)
    print("清理生成图重复文件")
    print("=" * 50)
    cleanup_duplicates(os.path.join(base_dir, "generated_images"))