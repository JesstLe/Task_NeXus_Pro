// Independent WPF rendering fixture for PresentMon transport verification.
// This is not a game benchmark and does not simulate Naraka workload or input latency.
using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;
using System.Windows.Threading;

public static class RenderFixture
{
    [STAThread]
    public static void Main()
    {
        var canvas = new Canvas { Background = Brushes.Black };
        var square = new Rectangle { Width = 80, Height = 80, Fill = Brushes.Cyan };
        Canvas.SetTop(square, 100);
        canvas.Children.Add(square);
        var movement = new TranslateTransform();
        square.RenderTransform = movement;
        var window = new Window { Title = "TN Render Fixture - not a game benchmark", Width = 640, Height = 360, Content = canvas };
        window.Loaded += delegate {
            movement.BeginAnimation(TranslateTransform.XProperty,
                new DoubleAnimation(0, 500, new Duration(TimeSpan.FromSeconds(2))) {
                    AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever
                });
        };
        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(25) };
        timer.Tick += delegate { timer.Stop(); window.Close(); };
        timer.Start();
        new Application().Run(window);
    }
}
