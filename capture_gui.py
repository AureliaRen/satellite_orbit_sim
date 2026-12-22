"""自动截图 —— 启动后请勿操作电脑，等待窗口自动关闭"""
import sys, os, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gui import OrbitSimulatorApp
import tkinter as tk
from PIL import ImageGrab

output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots", "new")
os.makedirs(output_dir, exist_ok=True)

step = 0
screenshots_taken = []


def capture(app, name):
    """截取窗口，强制置顶确保不被遮挡"""
    global step
    app.root.attributes("-topmost", True)
    app.root.lift()
    app.root.focus_force()
    app.root.update_idletasks()
    app.root.update()
    time.sleep(0.5)

    x = app.root.winfo_rootx()
    y = app.root.winfo_rooty()
    w = app.root.winfo_width()
    h = app.root.winfo_height()

    img = ImageGrab.grab(bbox=(x, y, x + w, y + h))

    app.root.attributes("-topmost", False)

    step += 1
    fname = f"{step:02d}_{name}.png"
    fpath = os.path.join(output_dir, fname)
    img.save(fpath)
    screenshots_taken.append(fpath)
    print(f"[{step}/9] {fname} saved ({w}x{h})")


def run_automated():
    root = tk.Tk()
    app = OrbitSimulatorApp(root)
    root.attributes("-topmost", True)
    root.lift()
    root.focus_force()

    def step1():
        capture(app, "main_window_empty")
        root.after(400, step2)

    def step2():
        app.preset_var.set("国际空间站 ISS (~400km LEO)")
        app._on_preset_selected()
        root.after(300, step3)

    def step3():
        app._add_preset()
        capture(app, "add_iss_satellite")
        root.after(300, step4)

    def step4():
        app.preset_var.set("天宫空间站 (~390km LEO)")
        app._on_preset_selected()
        app._add_preset()
        capture(app, "add_tiangong_satellite")
        root.after(300, step5)

    def step5():
        app.sim_hours_var.set("6")
        app.sim_dt_var.set("60")
        app._run_simulation()
        time.sleep(2)
        app.canvas_summary.draw()
        root.update_idletasks()
        root.update()
        time.sleep(0.3)
        capture(app, "simulation_complete_summary")
        root.after(400, step6)

    def step6():
        app.notebook.select(1)
        app.canvas_3d.draw()
        root.update_idletasks()
        root.update()
        root.after(600, step7)

    def step7():
        capture(app, "3d_orbit_view")
        root.after(300, step8)

    def step8():
        app.notebook.select(2)
        app.canvas_ground.draw()
        root.update_idletasks()
        root.update()
        root.after(600, step9)

    def step9():
        capture(app, "ground_track_view")
        root.after(300, step10)

    def step10():
        app._run_collision_check()
        time.sleep(0.8)
        for widget in root.winfo_children():
            if isinstance(widget, tk.Toplevel):
                widget.destroy()
        root.after(400, step11)

    def step11():
        capture(app, "distance_analysis")
        root.after(300, step12)

    def step12():
        app.preset_var.set("北斗MEO (~21528km)")
        app._on_preset_selected()
        app._add_preset()
        app.preset_var.set("闪电轨道 Molniya")
        app._on_preset_selected()
        app._add_preset()
        capture(app, "multi_satellite_list")
        root.after(300, step13)

    def step13():
        app._run_simulation()
        time.sleep(3)
        capture(app, "multi_orbit_simulation")
        root.after(400, step14)

    def step14():
        print(f"\n全部完成！{len(screenshots_taken)} 张截图已保存到 {output_dir}:")
        for f in screenshots_taken:
            print(f"  {os.path.basename(f)}")
        root.after(300, root.quit)

    root.after(1500, step1)
    root.mainloop()


if __name__ == "__main__":
    print("=" * 50)
    print("  请勿操作鼠标和键盘，窗口会自动截图")
    print("  截图过程约 40 秒，请耐心等待...")
    print("=" * 50)
    run_automated()
