#!/usr/bin/env pvpython

# 简单的 ParaView 离屏渲染测试脚本
# 逐步测试每个功能，找出问题所在

import os
print("🚀 开始 ParaView 离屏渲染测试...")

# 设置环境变量
if not os.environ.get('DISPLAY') or os.environ.get('DISPLAY') == '':
    print("🖥️ 检测到无GUI环境，设置软件渲染...")
    os.environ['LIBGL_ALWAYS_SOFTWARE'] = '1'
    os.environ['MESA_GL_VERSION_OVERRIDE'] = '3.3'

try:
    from paraview.simple import *
    print("✅ ParaView simple 模块导入成功")
    
    # 禁用自动相机重置
    paraview.simple._DisableFirstRenderCameraReset()
    print("✅ 相机设置完成")
    
    # 创建渲染视图
    print("🖼️ 创建渲染视图...")
    renderView1 = GetActiveViewOrCreate('RenderView')
    print("✅ 渲染视图创建成功")
    
    # 创建一个简单的几何体
    print("🔷 创建球体...")
    sphere = Sphere()
    print("✅ 球体创建成功")
    
    # 显示球体
    print("📊 显示球体...")
    sphereDisplay = Show(sphere, renderView1, 'GeometryRepresentation')
    print("✅ 球体显示成功")
    
    # 更新视图
    print("🔄 更新视图...")
    renderView1.Update()
    print("✅ 视图更新完成")
    
    # 尝试保存截图
    print("📸 尝试保存截图...")
    try:
        SaveScreenshot("test_sphere.png", renderView1)
        print("✅ 截图保存成功: test_sphere.png")
    except Exception as e:
        print(f"❌ 截图保存失败: {e}")
        
        # 尝试保存为其他格式
        try:
            print("📸 尝试保存为 JPG 格式...")
            SaveScreenshot("test_sphere.jpg", renderView1)
            print("✅ JPG 截图保存成功: test_sphere.jpg")
        except Exception as e2:
            print(f"❌ JPG 截图也失败: {e2}")
            
            # 尝试使用 SaveExtracts
            try:
                print("📸 尝试使用 SaveExtracts...")
                SaveExtracts()
                print("✅ SaveExtracts 成功")
            except Exception as e3:
                print(f"❌ SaveExtracts 也失败: {e3}")
                print("❌ 所有截图方法都失败了")
    
    print("🎉 基本功能测试完成！")
    
except Exception as e:
    print(f"❌ 测试过程中发生错误: {e}")
    import traceback
    traceback.print_exc()
